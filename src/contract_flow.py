import json
from pathlib import Path


# src/contract_flow.py

def prepare_contract_params(
    draft_data: dict,
    confirmed: dict,
    required: list[str]
) -> tuple[dict, list[str]]:
    # 把你昨天写的参数整理逻辑放在这里
    params = {
        key: draft_data[key]
        for key in ('company_name','unit_price')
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
    return {
        'status':'ready',
        'params':params
    }

