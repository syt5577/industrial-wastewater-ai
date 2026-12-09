import json
from pathlib import Path
import math 
import date

# src/contract_flow.py

def prepare_contract_params(
    draft_data: dict,
    confirmed: dict,
    required: list[str]
) -> tuple[dict, list[str]]:
    # 把你昨天写的参数整理逻辑放在这里
    params = {
        key: draft_data[key]
        for key in required
        if key in draft_data
    }

    params.update({
        key:value
        for key, value in confirmed.items()
        if key in required
    })
    missing = [
        key for key in required
        if params.get(key) in (None,'')
    ]
    return params,missing

def check_contract_ready(
    draft_data: dict,
    confirmed: dict,
    required: list[str]
) -> dict:
    params,missing = prepare_contract_params(draft_data,confirmed,required)
    if missing:
        return {
            'status':'need_info',
            'missing':missing
        }
    errors = validate_contract_params(params)
    if errors:
        return {
            'status':'invalid_input',
            'errors':errors
        }
    return {
        'status':'ready',
        'params':params
    }

def validate_contract_params(params: dict) -> dict:
    errors = {}
    try:
        unit_price = float(params["unit_price"])

        if not math.isfinite(unit_price) or unit_price <= 0:
            errors["unit_price"] = "污水处理单价必须大于0"

    except (ValueError, TypeError):
        errors["unit_price"] = "污水处理单价必须为有效数字"

    try:
        payment_days = float(params["payment_days"])

        if payment_days <= 0 or not payment_days.is_integer():
            errors["payment_days"] = "付款期限必须为正整数"

    except (ValueError, TypeError):
        errors["payment_days"] = "付款期限必须为有效数字"

    try:
        start = date.fromisoformat(params["contract_start"])
        end = date.fromisoformat(params["contract_end"])

        if start > end:
            errors["contract_end"] = "合同结束日期不能早于开始日期"

    except (ValueError, TypeError):
        errors["contract_date"] = "合同日期格式应为YYYY-MM-DD"
    try:
        tax_rate = float(str(params["tax_rate"]).strip().rstrip("%"))

        if not math.isfinite(tax_rate) or not 0 <= tax_rate <= 100:
            errors["tax_rate"] = "税率必须在0%至100%之间"

    except (ValueError, TypeError):
        errors["tax_rate"] = "税率格式不正确"
    
    for key, value in params.items():
        if key.startswith("wq_") and key != "wq_ph":
            try:
                number = float(value)

                if not math.isfinite(number) or number < 0:
                    errors[key] = "水质指标必须为非负有限数值"

            except (ValueError, TypeError):
                errors[key] = "水质指标必须为有效数字"
    return errors

