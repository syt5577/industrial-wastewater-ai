from pydantic import Field,BaseModel

class PricingInput(BaseModel):
    water_quality: dict[str, float] = Field(
        description=(
            "工业污水水质指标及浓度。"

            "COD、CODcr、化学需氧量 → COD_mg_L；"
            "CODS、CODs → CODS_mg_L；"
            "氨氮、NH4-N → NH4_N_mg_L；"
            "总磷、TP → TP_mg_L；"
            "总氮、TN → TN_mg_L；"
            "BOD5、生化需氧量 → BOD5_mg_L；"
            "悬浮物、SS → SS_mg_L；"
            "溶解性总固体、TDS → TDS_mg_L；"
            "总有机碳、TOC → TOC_mg_L；"
            "石油类、油 → OIL_mg_L；"
            "酚 → Phenol_mg_L；"
            "粪大肠菌群 → Fecal_coliform_MPN_L；"

            "除粪大肠菌群使用MPN/L外，其他指标默认单位为mg/L。"
            "必须提取用户明确提供的全部计价指标，不得遗漏或编造。"
            "pH和碱度不参与报价计算。"
            "必须严格保留用户输入的原始数值及正负号。"
            "即使用户提供负数或其他不合理数值，也必须原样提取。"
            "不得取绝对值，不得擅自修正非法数据。"
            "数据合法性由后端业务函数负责校验。"
        )
    )
