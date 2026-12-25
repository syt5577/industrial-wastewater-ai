from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from main import initial_rag, get_rag_answer, make_chat_model
from src.retrieval_config import load_retrieval_settings
from contextlib import asynccontextmanager
import pandas as pd
from src.tools import create_pricing_tool
from src.agent import pricing_agent
from pathlib import Path
import os
from typing import Literal
from src.contract_review import (
    ContractReviewResult,
    load_contract_docx,
    load_contract_rules,
    review_contract,
    export_contract_report
)
from tempfile import TemporaryDirectory
import base64
from fastapi import UploadFile, File, HTTPException
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from openai import OpenAIError
from src.generate_tanker_contract import generate_contract,REQUIRE
from src.contract_flow import check_contract_ready
from src.buesiness_router import route_business
from src.contract_extract import extract_contract_info,SYSTEM_PROMPT
from src.loader import IngestionUnavailableError
OUTPUT_DIR = Path(__file__).resolve().parent / "output"
PRICE_HISTORY_PATH = (Path(__file__).parent/'data'/'construct'/'price_history.xlsx')
@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    app.state.rag_unavailable = None
    try:
        app.state.rag_resources = initial_rag()
    except (IngestionUnavailableError, OpenAIError) as exc:
        app.state.rag_unavailable = (str(exc) if isinstance(exc, IngestionUnavailableError)
                                     else "无法初始化 RAG 向量索引，请检查 Embedding 服务。")
        app.state.rag_resources = None, None, None, make_chat_model(load_retrieval_settings())
    limits = {
        "COD_mg_L": 600,
        "CODS_mg_L": 300,
        "SS_mg_L": 200,
        "NH4_N_mg_L": 30,
        "TN_mg_L": 70,
        "TP_mg_L": 3.2,
        "TDS_mg_L": 1600,
        "BOD5_mg_L": 250,
        "TOC_mg_L": 150,
        "OIL_mg_L": 30,
        "Phenol_mg_L": 1.0,
        "Fecal_coliform_MPN_L": 10000
    }
    contract_llm = ChatOpenAI(
        api_key=os.getenv("HUOSHAN_API"),
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model="deepseek-v4-1-flash-261017"
    )

    app.state.contract_llm = contract_llm.with_structured_output(
        ContractReviewResult
    )

    history_df = pd.read_excel(PRICE_HISTORY_PATH,sheet_name='price_history')
    print("历史报价数据加载成功")
    print("数据量：", len(history_df))
    print("字段数量：", len(history_df.columns))

    app.state.pricing_tool = create_pricing_tool(
        history_df, limits, 10.0
    )
    print("报价工具初始化成功")
    yield

app = FastAPI(lifespan=lifespan)


@app.exception_handler(IngestionUnavailableError)
async def ingestion_unavailable(_request: Request, exc: IngestionUnavailableError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


class AgentRequest(BaseModel):
    business_type: Literal["rag", "pricing",'contract']
    payload: dict
class QuestionRequest(BaseModel):
    question: str
    debug: bool = False



def _ask_rag(question, *, debug=False):
    if reason := getattr(app.state, "rag_unavailable", None):
        raise IngestionUnavailableError(reason)
    bm25, vectorstore, documents, llm = app.state.rag_resources
    return get_rag_answer(question, bm25, vectorstore, documents, llm, details=True, debug=debug)


@app.post("/ask")
def ask(request: QuestionRequest):
    return {"question": request.question, **_ask_rag(request.question, debug=request.debug)}


def rag_handler(payload: dict) -> dict:
    return _ask_rag(payload["question"], debug=payload.get("debug") is True)


def pricing_handler(playload:dict)->dict:
    pricing_tool = app.state.pricing_tool
    _,_,_, llm = app.state.rag_resources
    question = playload['question']
    answer = pricing_agent(question,llm,pricing_tool)
    return {'answer':answer}
def contract_handler(payload: dict):
    _, _, _, llm = app.state.rag_resources

    action = payload.get('action')

    if action not in ['extract', 'check', 'generate']:
        raise HTTPException(
            status_code=400,
            detail='无效的action'
        )

    # 第一阶段：提取合同信息
    if action == 'extract':

        user_input = payload.get('user_input')

        response = extract_contract_info(user_input, llm)

        if response is None:
            raise HTTPException(
                status_code=502,
                detail='合同提取失败'
            )

        draft_data = response.model_dump(mode='json')

        tax_mapping = {
            True: '含税',
            False: '不含税',
            None: None
        }

        draft_data['tax_basis'] = tax_mapping.get(
            draft_data.get('tax_included')
        )

        return {
            'status': 'extracted',
            'draft_data': draft_data
        }

    # 第二阶段：检查合同参数
    elif action == 'check':

        draft_data = payload.get('draft_data', {})
        confirmed = payload.get('confirmed', {})

        check_status = check_contract_ready(
            draft_data,
            confirmed,
            REQUIRE
        )

        if check_status['status'] == 'need_info':
            return {
                'status': 'need_info',
                'missing': check_status.get('missing', [])
            }

        elif check_status['status'] == 'invalid_input':
            return {
                'status': 'invalid_input',
                'errors': check_status.get('errors', {})
            }

        elif check_status['status'] == 'ready':
            return {
                'status': 'confirmation_required',
                'params': check_status['params']
            }

    # 第三阶段：生成合同
    elif action == 'generate':

        params = payload.get('params', {})

        check_status = check_contract_ready({}, params, REQUIRE)

        if check_status['status'] != 'ready':
            return check_status

        params = check_status['params']

        output_path = OUTPUT_DIR / '生成文件.docx'

        generate_contract(params, output_path)

        return {
            'status': 'generated',
            'file_name': output_path.name
        }
@app.get("/download/{file_name}")
def download_contract(file_name:str):
     file_path = (OUTPUT_DIR/file_name).resolve()
     if not file_path.is_relative_to(OUTPUT_DIR.resolve()):
         raise HTTPException(status_code=404,detail='非法路径')
     if file_path.is_file():
         return FileResponse(
            file_path,
            filename=file_name)
     raise HTTPException(status_code=404,detail='文件不存在')

@app.post("/price")
def price(request: QuestionRequest):
    question = request.question
    bm25, vectorstore, documnts,llm=app.state.rag_resources
    pricing_tool = app.state.pricing_tool
    answer = pricing_agent(question, llm, pricing_tool)
    return {
        "question": question,
        "answer": answer
    }

""" @app.post("/contract-review")
def contract_review(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(
            status_code=400,
            detail='请上传DOCX格式的合同'
        )
    contract_docx = load_contract_docx(file.file)
    rule_path = Path(__file__).parent / "data/rules/contract_rules.json"
    rules = load_contract_rules(rule_path)
    results = review_contract(contract_docx,rules,app.state.contract_llm)
    with TemporaryDirectory() as tmp:
        report_path = Path(tmp)/"contract_review_report.docx"
        export_contract_report(
            results,
            report_path,
            file.filename
        )
        report_base64 = base64.b64encode(report_path.read_bytes()).decode("utf-8")
    return {
        "contract_name": file.filename,
        "total": len(results),
        "results": [
            result.model_dump()
            for result in results
        ],
        "report_base64":report_base64

    } """
@app.post('/agent')
def agent(request: AgentRequest):
    handlers = {
        "rag": rag_handler,
        "pricing": pricing_handler,
        "contract": contract_handler
    }
    return route_business(
        request.business_type,
        request.payload,
        handlers
    )
