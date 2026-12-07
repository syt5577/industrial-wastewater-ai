# 工业污水智能辅助系统 API 接口文档

## 1. 基本信息

- 系统版本：V1.0
- 后端框架：FastAPI
- Base URL：http://127.0.0.1:8000
- 数据传输格式：JSON
- 字符编码：UTF-8

## 2. 统一业务入口

- 请求地址：`/agent`
- 请求方法：POST
- Content-Type：application/json

### 请求参数

| 字段名 | 类型 | 是否必填 | 说明 |
| --- | --- | --- | --- |
| business_type | string | 是 | 业务类型 |
| payload | object | 是 | 具体业务请求参数 |

business_type 支持以下取值：

- rag：知识库问答
- pricing：污水报价
- contract：合同助手

## 3. 合同助手

### 3.1 合同信息提取（extract）

#### 功能说明

根据用户输入的自然语言，调用大模型提取合同基础信息，并转换为合同业务所需的数据格式。

#### 请求参数（payload 内部）

| 字段名 | 类型 | 是否必填 | 说明 |
| --- | --- | --- | --- |
| action | string | 是 | 固定为 extract |
| user_input | string | 是 | 用户输入的自然语言 |

#### 请求示例

```json
{
    "business_type": "contract",
    "payload": {
        "action": "extract",
        "user_input": "北京测试有限公司，罐车运输，25元每吨，含税，每月结算一次"
    }
}
```

#### 响应参数

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| status | string | 提取状态，成功时为 extracted |
| draft_data | object | 提取后的合同草稿数据 |

draft_data 字段说明：

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| company_name | string / null | 甲方公司名称 |
| transport_type | string / null | tanker 或 pipeline |
| unit_price | string / null | 单价，元/吨 |
| tax_included | boolean / null | 是否含税 |
| special_requirements | array[string] | 特殊商务要求 |
| tax_basis | string / null | 含税或不含税 |

#### 响应示例

```json
{
    "status": "extracted",
    "draft_data": {
        "company_name": "北京测试有限公司",
        "transport_type": "tanker",
        "unit_price": "25",
        "tax_included": true,
        "special_requirements": [
            "每月结算一次"
        ],
        "tax_basis": "含税"
    }
}
```

#### HTTP 状态码

| 状态码 | 说明 |
| --- | --- |
| 200 | 合同信息提取成功 |
| 400 | action 不合法 |
| 422 | 请求体不符合接口定义 |
| 502 | 合同信息提取失败 |

#### 后续操作

前端接收 draft_data，将提取出的信息填充到合同表单中。

用户可以对已有信息进行修改，并补充缺失的合同字段。完成后调用 check 操作。

---

### 3.2 合同参数检查（check）

#### 功能说明

将 LLM 提取的初始合同参数（draft_data）与用户补充、修改的参数（confirmed）进行合并，并检查合同必填字段是否完整。

其中 confirmed 中的字段优先级高于 draft_data。

若必填字段不完整，返回缺失字段列表；若参数完整，则返回完整合同参数，供前端展示并进行最终人工确认。

#### 请求参数（payload 内部）

| 字段名 | 类型 | 是否必填 | 说明 |
| --- | --- | --- | --- |
| action | string | 是 | 固定为 check |
| draft_data | object | 是 | LLM 提取的初始合同参数 |
| confirmed | object | 否 | 用户补充或修改的合同参数 |

#### 请求示例

```json
{
    "business_type": "contract",
    "payload": {
        "action": "check",
        "draft_data": {
            "company_name": "北京测试有限公司",
            "unit_price": "22",
            "tax_basis": "含税"
        },
        "confirmed": {
            "unit_price": "35",
            "company_credit_code": "91110000TEST123456"
        }
    }
}
```

#### 响应参数

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| status | string | 检查结果状态 |
| missing | array[string] | 缺失的必填字段，参数不完整时返回 |
| params | object | 合并后的完整合同参数，参数完整时返回 |

#### 响应示例一：参数不完整

```json
{
    "status": "need_info",
    "missing": [
        "registered_address",
        "source_address",
        "contract_start",
        "contract_end"
    ]
}
```

#### 响应示例二：参数完整

```json
{
    "status": "confirmation_required",
    "params": {
        "company_name": "北京测试有限公司",
        "company_credit_code": "91110000TEST123456",
        "registered_address": "北京市房山区测试路1号",
        "source_address": "北京市房山区测试工业园",
        "contract_start": "2027-01-01",
        "contract_end": "2027-12-31",
        "wastewater_name": "工业生产废水",
        "unit_price": "35",
        "tax_basis": "含税",
        "tax_rate": "6%",
        "reconciliation_day": "每月5日前",
        "settlement_cycle": "自然月",
        "payment_days": 30,
        "client_contact_name": "张先生",
        "client_contact_phone": "13800000000",
        "wq_codcr": 500,
        "wq_cods": 300,
        "wq_bod5": 250,
        "wq_ss": 200,
        "wq_nh4_n": 30,
        "wq_tn": 70,
        "wq_tp": 3.2,
        "wq_oil": 30,
        "wq_tds": 1600,
        "wq_ph": 7.5
    }
}
```

#### HTTP 状态码

| 状态码 | 说明 |
| --- | --- |
| 200 | 参数检查完成，包括参数完整或不完整 |
| 400 | action 不合法 |
| 422 | 请求体不符合接口定义 |

#### 后续操作

- 如果返回 need_info，前端展示缺失字段，用户补充后再次调用 check。
- 如果返回 confirmation_required，前端展示完整合同参数，由用户进行最终核实。
- 用户确认无误后，点击生成合同按钮，调用 generate 操作。

---

### 3.3 合同生成（generate）

#### 功能说明

用户完成合同参数核实并点击确认生成后，后端接收合同参数，重新执行完整性检查。

若参数完整，则调用合同模板生成模块，生成 Word 合同文件；若参数不完整，则返回缺失字段列表。

#### 请求参数（payload 内部）

| 字段名 | 类型 | 是否必填 | 说明 |
| --- | --- | --- | --- |
| action | string | 是 | 固定为 generate |
| draft_data | object | 是 | LLM 提取的初始合同参数 |
| confirmed | object | 否 | 用户补充、修改及最终确认的合同参数 |

#### 请求示例

```json
{
    "business_type": "contract",
    "payload": {
        "action": "generate",
        "draft_data": {
            "company_name": "北京测试有限公司",
            "unit_price": "25",
            "tax_basis": "含税"
        },
        "confirmed": {
            "company_credit_code": "91110000TEST123456",
            "registered_address": "北京市房山区测试路1号",
            "source_address": "北京市房山区测试工业园",
            "contract_start": "2027-01-01",
            "contract_end": "2027-12-31",
            "wastewater_name": "工业生产废水",
            "tax_rate": "6%",
            "reconciliation_day": "每月5日前",
            "settlement_cycle": "自然月",
            "payment_days": 30,
            "client_contact_name": "张先生",
            "client_contact_phone": "13800000000",
            "wq_codcr": 500,
            "wq_cods": 300,
            "wq_bod5": 250,
            "wq_ss": 200,
            "wq_nh4_n": 30,
            "wq_tn": 70,
            "wq_tp": 3.2,
            "wq_oil": 30,
            "wq_tds": 1600,
            "wq_ph": 7.5
        }
    }
}
```

#### 响应参数

| 字段名 | 类型 | 说明 |
| --- | --- | --- |
| status | string | 生成结果状态 |
| file_name | string | 生成的合同文件名称，成功时返回 |
| missing | array[string] | 缺失的必填字段，参数不完整时返回 |

#### 响应示例一：生成成功

```json
{
    "status": "generated",
    "file_name": "生成文件.docx"
}
```

#### 响应示例二：参数不完整

```json
{
    "status": "need_info",
    "missing": [
        "company_credit_code",
        "contract_start"
    ]
}
```

#### HTTP 状态码

| 状态码 | 说明 |
| --- | --- |
| 200 | 合同生成成功或参数检查完成但存在缺失 |
| 400 | action 不合法 |
| 422 | 请求体不符合接口定义 |
| 500 | 合同生成过程中发生未处理的服务器异常 |

#### 后续操作

前端接收生成结果中的 file_name，调用合同文件下载接口，获取生成的 Word 合同文件。

---

### 3.4 合同文件下载（download）

#### 功能说明

根据合同生成接口返回的文件名称，从后端指定输出目录中获取 Word 合同文件，并通过 HTTP 响应返回给前端。

#### 请求地址

`/download/{file_name}`

#### 请求方法

GET

#### 请求参数

| 字段名 | 类型 | 是否必填 | 说明 |
| --- | --- | --- | --- |
| file_name | string | 是 | 合同生成接口返回的文件名称 |

#### 请求示例

```http
GET /download/生成文件.docx
```

#### 响应结果

- 成功：返回 Word 文件（二进制文件流）。
- 失败：返回文件不存在等错误信息。

#### HTTP 状态码

| 状态码 | 说明 |
| --- | --- |
| 200 | 文件下载成功 |
| 400 | 文件不存在或请求参数不合法 |

#### 后续操作

前端接收文件流，提供合同文件下载功能，完成合同助手的业务流程。