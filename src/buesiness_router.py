def route_business(
    business_type: str,
    payload: dict,
    handlers: dict
):
    if business_type not in handlers:
        raise ValueError(f'不支持的业务类型{business_type}')
    return handlers[business_type](payload)
