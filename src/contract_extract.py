
from pydantic import Field, BaseModel
from decimal import Decimal
from typing import Literal


SYSTEM_PROMPT = """
你是一名工业污水处理合同信息提取助手。

你的任务是从用户提供的自然语言中提取合同参数。

必须严格按照输出 Schema 返回数据。

一、提取原则

1. 仅提取用户明确提供的信息，不得编造。
2. 未提供的字段返回 None。
3. 所有字段都必须尝试提取，不要因为部分字段缺失而放弃其他字段。
4. 数值型水质指标必须提取为数字。
5. 单价统一使用元/吨。
6. 罐车运输为 tanker，管线运输为 pipeline。
7. tax_included：含税为 True，不含税为 False，未说明为 None。
8. 税率保留原始表达，例如 6%。
9. 特殊商务要求逐条提取。
10. 不得根据常见合同惯例自行推断付款期限、结算周期等信息。

二、合同字段

公司信息：
- company_name：甲方公司名称
- company_credit_code：统一社会信用代码
- registered_address：注册地址
- source_address：污水来源地址
- client_contact_name：客户联系人
- client_contact_phone：客户联系电话

合同信息：
- contract_start：合同开始日期
- contract_end：合同结束日期
- wastewater_name：污水名称
- unit_price：污水处理单价
- tax_included：是否含税
- tax_rate：税率
- reconciliation_day：对账日期
- settlement_cycle：结算周期
- payment_days：付款期限（天）

水质指标：
- wq_codcr：CODcr
- wq_cods：CODs
- wq_bod5：BOD5
- wq_ss：悬浮物SS
- wq_nh4_n：氨氮NH4-N
- wq_tn：总氮TN
- wq_tp：总磷TP
- wq_oil：石油类
- wq_tds：溶解性总固体TDS
- wq_ph：pH值

其他字段：
- transport_type：运输方式
- special_requirements：特殊商务要求

注意：
不要将未明确提供的信息补充为常见默认值。
"""


class ContractDraft(BaseModel):

    # ==============================
    # 一、公司基本信息
    # ==============================

    company_name: str | None = Field(
        default=None,
        description="甲方完整公司名称"
    )

    company_credit_code: str | None = Field(
        default=None,
        description="统一社会信用代码"
    )

    registered_address: str | None = Field(
        default=None,
        description="注册地址"
    )

    source_address: str | None = Field(
        default=None,
        description="污水来源地址"
    )

    client_contact_name: str | None = Field(
        default=None,
        description="客户联系人姓名"
    )

    client_contact_phone: str | None = Field(
        default=None,
        description="客户联系电话"
    )

    # ==============================
    # 二、合同基本信息
    # ==============================

    contract_start: str | None = Field(
        default=None,
        description="合同开始日期"
    )

    contract_end: str | None = Field(
        default=None,
        description="合同结束日期"
    )

    wastewater_name: str | None = Field(
        default=None,
        description="污水名称"
    )

    unit_price: Decimal | None = Field(
        default=None,
        description="污水处理单价，单位元/吨"
    )

    tax_included: bool | None = Field(
        default=None,
        description="含税 True，不含税 False，未说明 None"
    )

    tax_rate: str | None = Field(
        default=None,
        description="税率，例如6%"
    )

    reconciliation_day: str | None = Field(
        default=None,
        description="对账日期"
    )

    settlement_cycle: str | None = Field(
        default=None,
        description="结算周期"
    )

    payment_days: int | None = Field(
        default=None,
        description="付款期限，单位天"
    )

    # ==============================
    # 三、水质指标
    # ==============================

    wq_codcr: Decimal | None = Field(
        default=None,
        description="CODcr浓度，mg/L"
    )

    wq_cods: Decimal | None = Field(
        default=None,
        description="CODs浓度，mg/L"
    )

    wq_bod5: Decimal | None = Field(
        default=None,
        description="BOD5浓度，mg/L"
    )

    wq_ss: Decimal | None = Field(
        default=None,
        description="悬浮物SS浓度，mg/L"
    )

    wq_nh4_n: Decimal | None = Field(
        default=None,
        description="氨氮NH4-N浓度，mg/L"
    )

    wq_tn: Decimal | None = Field(
        default=None,
        description="总氮TN浓度，mg/L"
    )

    wq_tp: Decimal | None = Field(
        default=None,
        description="总磷TP浓度，mg/L"
    )

    wq_oil: Decimal | None = Field(
        default=None,
        description="石油类浓度，mg/L"
    )

    wq_tds: Decimal | None = Field(
        default=None,
        description="TDS浓度，mg/L"
    )

    wq_ph: Decimal | None = Field(
        default=None,
        description="pH值"
    )

    # ==============================
    # 四、扩展信息
    # ==============================

    transport_type: Literal["tanker", "pipeline"] | None = Field(
        default=None,
        description="罐车为tanker，管线为pipeline"
    )

    special_requirements: list[str] = Field(
        default_factory=list,
        description="特殊商务要求，每项单独一个字符串"
    )


def extract_contract_info(
    user_input: str,
    llm,
    max_attempts: int = 2
) -> ContractDraft | None:

    structured_llm = llm.with_structured_output(
        ContractDraft,
        extra_body={"enable_thinking": False}
    )

    messages = [
        ("system", SYSTEM_PROMPT),
        ("human", user_input)
    ]

    for attempt in range(1, max_attempts + 1):
        try:
            response = structured_llm.invoke(messages)
            return response

        except Exception as e:
            print(f"第{attempt}次合同信息提取失败：{e}")

    return None
