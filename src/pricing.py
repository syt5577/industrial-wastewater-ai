import pandas as pd

class PricingInputError(ValueError):
    pass


def analyze_wastewater_price(
    water_quality: dict,
    history_df: pd.DataFrame,
    limits: dict,
    base_cost: float
) -> dict:
    if not water_quality:
        raise PricingInputError("缺水质数据，无法进行报价")
    if any(value < 0 for value in water_quality.values()):
        raise PricingInputError("水质数据中存在负值，无法进行报价" )
    pricing_indicator = [indicator for indicator in water_quality if indicator in limits]
    if not pricing_indicator:
        raise PricingInputError('缺少有效计价指标，无法进行报价')
    unpriced_indicators = [indicator for indicator in water_quality if indicator not in limits] 
    ratios = {}
    for indicator in pricing_indicator:
        ratios[indicator] = water_quality[indicator] / limits[indicator]
    if ratios:
        max_indicator = max(ratios,key=ratios.get)
        max_ratio = ratios[max_indicator]
        pricing_multiplier = max(max_ratio,1.2)
        minimum_multiplier_applied = max_ratio < 1.2
        rule_price =round(base_cost * pricing_multiplier,2)
    else:
        max_indicator = None
        max_ratio = None
        rule_price = None
        pricing_multiplier = None
        minimum_multiplier_applied = None
    features = [feature for feature in water_quality if feature in history_df.columns and feature in limits]
    if features:
        diff_df = pd.DataFrame(index=history_df.index)
        for column in features:
            diff_column = column.replace('_mg_L','_diff')
            diff_df[diff_column] = (history_df[column] - water_quality[column]).abs()/limits[column]
        matched_count = diff_df.notna().sum(axis=1)
        diff_df['distance'] = diff_df.mean(axis=1)
        diff_df['matched_count'] = matched_count
        diff_df['coverage'] = matched_count / len(pricing_indicator)
        top3 = (diff_df.
                dropna(subset=['distance']).
                sort_values('distance').
                head(3))
        price_columns = [
        'case_id',
        'customer_name',
        'initial_quote_yuan_per_t',
        'agreed_price_yuan_per_t',
        'actual_settlement_price_yuan_per_t'
            ]
        historical_cases = history_df.loc[top3.index, price_columns].copy()
        historical_cases['distance'] = top3['distance']
        historical_cases['matched_count'] = top3['matched_count']
        historical_cases['coverage'] = top3['coverage']
        historical_cases = historical_cases.astype(object).where(pd.notna(historical_cases), None)
        historical_cases = historical_cases.to_dict(orient = 'records')
    else:
        historical_cases = []
    return {
    'base_cost': base_cost,
    'input_water_quality': water_quality,
    'ratios': ratios,
    'max_indicator': max_indicator,
    'max_ratio': max_ratio,
    'pricing_multiplier': pricing_multiplier,
    'minimum_multiplier': 1.2,
    'minimum_multiplier_applied': minimum_multiplier_applied,
    'rule_price': rule_price,
    'historical_cases': historical_cases,
    'unpriced_indicators': unpriced_indicators
}

                
    


    