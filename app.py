import base64
from urllib.parse import quote

import requests
import streamlit as st


st.set_page_config(
    page_title="工业污水智能业务助手",
    page_icon="💧",
    layout="wide",
)

BASE_URL = "http://127.0.0.1:8000"
AGENT_URL = f"{BASE_URL}/agent"
DOWNLOAD_URL = f"{BASE_URL}/download"
CONTRACT_REVIEW_URL = f"{BASE_URL}/contract-review"

CONTRACT_FIELDS = {
    "company_name": "甲方公司名称",
    "company_credit_code": "统一社会信用代码",
    "registered_address": "注册地址",
    "source_address": "污水来源地址",
    "contract_start": "合同开始日期",
    "contract_end": "合同结束日期",
    "wastewater_name": "污水名称",
    "unit_price": "污水处理单价（元/吨）",
    "tax_basis": "计税方式（含税/不含税）",
    "tax_rate": "税率",
    "reconciliation_day": "对账日期",
    "settlement_cycle": "结算周期",
    "payment_days": "付款期限（天）",
    "client_contact_name": "客户联系人",
    "client_contact_phone": "客户联系电话",
    "wq_codcr": "CODcr（mg/L）",
    "wq_cods": "CODs（mg/L）",
    "wq_bod5": "BOD5（mg/L）",
    "wq_ss": "悬浮物SS（mg/L）",
    "wq_nh4_n": "氨氮NH4-N（mg/L）",
    "wq_tn": "总氮TN（mg/L）",
    "wq_tp": "总磷TP（mg/L）",
    "wq_oil": "石油类（mg/L）",
    "wq_tds": "溶解性总固体TDS（mg/L）",
    "wq_ph": "pH值",
}


# -------------------- 通用请求与下载 --------------------

def call_api(request_data: dict, url: str = AGENT_URL, timeout: int = 100) -> dict:
    """调用 FastAPI POST 接口，返回 JSON 字典。"""
    try:
        response = requests.post(url, json=request_data, timeout=timeout)
    except requests.exceptions.ConnectionError:
        st.error("无法连接后端服务，请确认 FastAPI 已经启动。")
        st.stop()
    except requests.exceptions.Timeout:
        st.error("请求超时，请稍后重试。")
        st.stop()
    except requests.exceptions.RequestException as exc:
        st.error(f"HTTP 请求发生异常：{exc}")
        st.stop()

    if response.status_code != 200:
        st.error(
            f"请求失败，HTTP 状态码：{response.status_code}\n\n"
            f"后端返回：{response.text}"
        )
        st.stop()

    try:
        data = response.json()
    except ValueError:
        st.error("后端返回的数据不是有效 JSON。")
        st.stop()

    if not isinstance(data, dict):
        st.error("后端返回格式不正确，预期为 JSON 对象。")
        st.stop()
    return data


def download_contract(file_name: str) -> bytes:
    """调用 GET /download/{file_name}，返回 Word 文件二进制内容。"""
    safe_name = quote(file_name, safe="")
    url = f"{DOWNLOAD_URL}/{safe_name}"

    try:
        response = requests.get(url, timeout=100)
    except requests.exceptions.ConnectionError:
        st.error("无法连接后端下载服务，请确认 FastAPI 已经启动。")
        st.stop()
    except requests.exceptions.Timeout:
        st.error("合同文件下载超时，请稍后重试。")
        st.stop()
    except requests.exceptions.RequestException as exc:
        st.error(f"下载请求发生异常：{exc}")
        st.stop()

    if response.status_code != 200:
        st.error(
            f"下载失败，HTTP 状态码：{response.status_code}\n\n"
            f"后端返回：{response.text}"
        )
        st.stop()
    return response.content


def clear_contract_form_widgets() -> None:
    for field_name in CONTRACT_FIELDS:
        st.session_state.pop(f"contract_field_{field_name}", None)


def reset_contract() -> None:
    for key in (
        "contract_draft_data",
        "contract_confirmed",
        "contract_params",
        "contract_file_name",
        "contract_file_data",
        "contract_user_input",
    ):
        st.session_state.pop(key, None)
    clear_contract_form_widgets()
    st.session_state["contract_stage"] = "input"


def display_value(value) -> str:
    return "" if value is None else str(value)


# -------------------- 知识库问答 --------------------

def render_rag() -> None:
    st.subheader("知识库问答")
    with st.form("rag_question_form"):
        question = st.text_area(
            "请输入知识库问题",
            placeholder="例如：污水接收的标准是什么？",
            key="rag_question_input",
        )
        submitted = st.form_submit_button("提交问题")

    if submitted:
        if not question.strip():
            st.warning("请输入问题。")
        else:
            request_data = {
                "business_type": "rag",
                "payload": {"question": question.strip()},
            }
            with st.spinner("正在检索知识库并生成回答..."):
                data = call_api(request_data)
            st.session_state["rag_last_answer"] = data.get(
                "answer", "后端没有返回 answer 字段。"
            )

    if "rag_last_answer" in st.session_state:
        st.markdown("#### 回答")
        st.markdown(st.session_state["rag_last_answer"])


# -------------------- 智能报价 --------------------

def render_price() -> None:
    st.subheader("智能报价助手")
    with st.form("pricing_question_form"):
        question = st.text_area(
            "请输入污水报价需求",
            placeholder=(
                "例如：COD 500mg/L，氨氮 300mg/L，总磷 30mg/L，"
                "请计算制度报价并参考历史案例。"
            ),
            key="pricing_question_input",
        )
        submitted = st.form_submit_button("开始报价")

    if submitted:
        if not question.strip():
            st.warning("请输入报价需求。")
        else:
            request_data = {
                "business_type": "pricing",
                "payload": {"question": question.strip()},
            }
            with st.spinner("正在分析水质指标并计算报价..."):
                data = call_api(request_data)
            st.session_state["pricing_last_answer"] = data.get(
                "answer", "后端没有返回 answer 字段。"
            )

    if "pricing_last_answer" in st.session_state:
        st.markdown("#### 报价分析结果")
        st.markdown(st.session_state["pricing_last_answer"])


# -------------------- 合同生成 --------------------

def render_contract() -> None:
    st.subheader("合同生成助手")

    if "contract_stage" not in st.session_state:
        st.session_state["contract_stage"] = "input"

    stage = st.session_state["contract_stage"]

    if stage == "input":
        st.markdown("#### 第一步：输入合同需求")
        user_input = st.text_area(
            "请输入合同需求",
            key="contract_user_input",
            placeholder=(
                "例如：北京测试有限公司，罐车运输，25元每吨，"
                "含税，每月结算一次。"
            ),
        )

        if st.button("提取合同信息", key="extract_contract_button"):
            if not user_input.strip():
                st.warning("请先输入合同需求。")
            else:
                request_data = {
                    "business_type": "contract",
                    "payload": {
                        "action": "extract",
                        "user_input": user_input.strip(),
                    },
                }
                with st.spinner("正在提取合同信息..."):
                    data = call_api(request_data)

                if data.get("status") == "extracted":
                    clear_contract_form_widgets()
                    st.session_state["contract_draft_data"] = data.get(
                        "draft_data", {}
                    )
                    st.session_state.pop("contract_confirmed", None)
                    st.session_state.pop("contract_params", None)
                    st.session_state.pop("contract_file_name", None)
                    st.session_state.pop("contract_file_data", None)
                    st.session_state["contract_stage"] = "editing"
                    st.rerun()
                else:
                    st.error(f"合同信息提取未成功：{data}")

    elif stage == "editing":
        st.markdown("#### 第二步：补充并检查合同参数")
        draft_data = st.session_state.get("contract_draft_data", {})

        if not isinstance(draft_data, dict):
            st.error("合同草稿数据格式不正确，请重新输入合同需求。")
            if st.button("重新开始", key="restart_bad_draft"):
                reset_contract()
                st.rerun()
            return

        form_data = draft_data.copy()
        form_data.update(st.session_state.get("contract_confirmed", {}))
        confirmed = {}

        with st.form("contract_parameter_form"):
            for field_name, label in CONTRACT_FIELDS.items():
                widget_key = f"contract_field_{field_name}"
                if widget_key not in st.session_state:
                    st.session_state[widget_key] = display_value(
                        form_data.get(field_name)
                    )
                confirmed[field_name] = st.text_input(
                    label,
                    key=widget_key,
                )
            submitted = st.form_submit_button("提交检查")

        if submitted:
            st.session_state["contract_confirmed"] = confirmed
            request_data = {
                "business_type": "contract",
                "payload": {
                    "action": "check",
                    "draft_data": draft_data,
                    "confirmed": confirmed,
                },
            }
            with st.spinner("正在检查合同参数..."):
                data = call_api(request_data)

            status = data.get("status")
            if status == "need_info":
                st.warning("合同参数尚不完整，请补充以下信息：")
                for field_name in data.get("missing", []):
                    st.write(f"- {CONTRACT_FIELDS.get(field_name, field_name)}")

            elif data.get("status") == "invalid_input":
                st.error("合同参数存在错误，请修改后重新生成：")

                for field_name, message in data.get("errors", {}).items():
                    st.write(
                        f"- {CONTRACT_FIELDS.get(field_name, field_name)}：{message}"
                    )
            elif status == "confirmation_required":
                st.session_state["contract_params"] = data["params"]
                st.session_state["contract_stage"] = "confirming"
                st.rerun()
            else:
                st.error(f"合同参数检查返回了未预期的结果：{data}")

    elif stage == "confirming":
        st.markdown("#### 第三步：最终确认合同参数")
        st.info("请核实以下参数。确认无误后，系统将生成 Word 合同。")
        params = st.session_state.get("contract_params")

        if not isinstance(params, dict):
            st.error("没有找到待确认的合同参数，请返回重新检查。")
            if st.button("返回参数填写", key="back_to_edit_missing_params"):
                st.session_state["contract_stage"] = "editing"
                st.rerun()
            return

        st.json(params)
        col1, col2 = st.columns(2)
        with col1:
            if st.button("确认参数正确", key="confirm_contract_button"):
                st.session_state["contract_stage"] = "generate"
                st.rerun()
        with col2:
            if st.button("需要修改", key="edit_contract_button"):
                st.session_state["contract_stage"] = "editing"
                st.rerun()

    elif stage == "generate":
        st.markdown("#### 第四步：生成合同")
        params = st.session_state.get("contract_params")

        if not isinstance(params, dict):
            st.error("没有找到合同参数，请返回重新填写。")
            st.session_state["contract_stage"] = "editing"
            st.rerun()
            return

        request_data = {
            "business_type": "contract",
            "payload": {
                "action": "generate",
                "params": params,
            },
        }
        with st.spinner("正在生成 Word 合同..."):
            data = call_api(request_data)

        if data.get("status") == "generated":
            st.session_state["contract_file_name"] = data["file_name"]
            st.session_state.pop("contract_file_data", None)
            st.session_state["contract_stage"] = "complete"
            st.rerun()
        elif data.get("status") == "need_info":
            st.warning("生成前检查发现参数缺失，请返回补充。")
            for field_name in data.get("missing", []):
                st.write(f"- {CONTRACT_FIELDS.get(field_name, field_name)}")
            st.session_state["contract_confirmed"] = params
            st.session_state["contract_stage"] = "editing"
            st.rerun()
        else:
            st.error(f"合同生成未成功：{data}")

    elif stage == "complete":
        st.success("合同生成成功！")
        file_name = st.session_state.get("contract_file_name")
        if not file_name:
            st.error("没有找到生成的合同文件名。")
            return

        st.write(f"文件名称：{file_name}")
        if "contract_file_data" not in st.session_state:
            with st.spinner("正在获取合同文件..."):
                st.session_state["contract_file_data"] = download_contract(
                    file_name
                )

        st.download_button(
            label="下载合同",
            data=st.session_state["contract_file_data"],
            file_name=file_name,
            mime=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
            key="download_generated_contract",
        )

        if st.button("重新生成合同", key="new_contract_button"):
            reset_contract()
            st.rerun()

    else:
        st.error(f"未知的合同流程状态：{stage}")
        if st.button("重置合同流程", key="reset_unknown_contract_stage"):
            reset_contract()
            st.rerun()


# -------------------- 合同审查 --------------------

# def render_contract_review() -> None:
#     st.subheader("合同审查助手")
#     st.write("上传 DOCX 格式合同，系统将根据后端配置的审查规则进行检查。")

#     uploaded_file = st.file_uploader(
#         "上传待审查的合同",
#         type=["docx"],
#         key="contract_review_upload",
#     )

#     if st.button("开始审查", key="start_contract_review"):
#         if uploaded_file is None:
#             st.warning("请先上传 DOCX 格式的合同。")
#         else:
#             files = {
#                 "file": (
#                     uploaded_file.name,
#                     uploaded_file.getvalue(),
#                     "application/vnd.openxmlformats-officedocument."
#                     "wordprocessingml.document",
#                 )
#             }
#             try:
#                 with st.spinner("正在审查合同，请稍候..."):
#                     response = requests.post(
#                         CONTRACT_REVIEW_URL,
#                         files=files,
#                         timeout=600,
#                     )
#                     response.raise_for_status()
#                     review_data = response.json()
#                 st.session_state["contract_review_result"] = review_data

#             except requests.exceptions.ConnectionError:
#                 st.error("无法连接后端服务，请确认 FastAPI 已经启动。")
#             except requests.exceptions.Timeout:
#                 st.error("合同审查超时，请稍后重试。")
#             except requests.exceptions.HTTPError:
#                 st.error(
#                     f"合同审查请求失败：HTTP {response.status_code}\n\n"
#                     f"{response.text}"
#                 )
#             except requests.exceptions.RequestException as exc:
#                 st.error(f"合同审查请求发生异常：{exc}")
#             except ValueError:
#                 st.error("后端返回的数据不是有效的 JSON。")

#     review_data = st.session_state.get("contract_review_result")
#     if review_data:
#         st.success(f"审查完成，共 {review_data.get('total', 0)} 项。")

#         for index, result in enumerate(review_data.get("results", []), start=1):
#             rule_id = result.get("rule_id", f"规则 {index}")
#             status = result.get("status", "未注明状态")
#             with st.expander(f"{rule_id}：{status}", expanded=True):
#                 st.write("**合同原文：**", result.get("evidence") or "无")
#                 st.write("**存在问题：**", result.get("issue") or "无")
#                 st.write("**修改建议：**", result.get("suggestion") or "无")

#         report_base64 = review_data.get("report_base64")
#         if report_base64:
#             try:
#                 report_data = base64.b64decode(report_base64)
#                 st.download_button(
#                     label="下载 Word 审查报告",
#                     data=report_data,
#                     file_name="合同审查报告.docx",
#                     mime=(
#                         "application/vnd.openxmlformats-officedocument."
#                         "wordprocessingml.document"
#                     ),
#                     key="download_contract_review_report",
#                 )
#             except (ValueError, TypeError):
#                 st.error("审查报告解码失败，请重新执行合同审查。")


# -------------------- 统一页面入口 --------------------

st.title("工业污水智能业务助手")
st.caption("知识库问答 · 智能报价 · 合同生成 ")

mode = st.radio(
    "请选择功能",
    ["知识库问答", "智能报价", "合同生成"],
    horizontal=True,
    key="app_mode",
)

if mode == "知识库问答":
    render_rag()
elif mode == "智能报价":
    render_price()
elif mode == "合同生成":
    render_contract()