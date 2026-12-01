from pydantic import Field,BaseModel
from decimal import Decimal
from typing import Literal
SYSTEM_PROMPT = """
你是一名工业污水处理合同信息提取助手。

请根据用户输入提取合同相关信息。

要求：
1. 仅提取用户明确提供的信息，不得编造。
2. 未提供的字段返回 None。
3. 单价统一使用元/吨。
4. 罐车运输为 tanker，管线运输为 pipeline。
5. 特殊商务要求逐条提取。
6. 不得擅自推断含税状态。
"""
class ContractDraft(BaseModel):
    company_name: str | None = Field(
        default=None,
        description="甲方完整公司名称，未提供则 None"
    )

    transport_type: Literal["tanker", "pipeline"] | None = Field(
        default=None,
        description="罐车为 tanker，管线为 pipeline"
    )

    unit_price: Decimal | None = Field(
        default=None,
        description="污水处理单价，单位元/吨，无信息则 None"
    )

    tax_included: bool | None = Field(
        default=None,
        description="含税 True，不含税 False，未说明 None"
    )

    special_requirements: list[str] = Field(
        default_factory=list,
        description="特殊商务要求，每项单独一个字符串"
    )
def extract_contract_info(user_input:str,llm,max_attempts:int = 2)->ContractDraft|None:
    structured_llm = llm.with_structured_output(ContractDraft,extra_body={"enable_thinking": False})
    messages = [
        ('system',SYSTEM_PROMPT),
        ('human',user_input)
    ]
    for attempt in range(1,max_attempts+1):
        try:
            response = structured_llm.invoke(messages)
            return response
        except Exception as e:
            print('错误为：',e)
    return None


