"""业务异常及开发方案 §4.5 的 HTTP 状态码映射。"""

HTTP_STATUS = {
    'VALIDATION_ERROR': 400,
    'UNAUTHENTICATED': 401,
    'FORBIDDEN': 403,
    'NOT_FOUND': 404,
    'INVALID_STATE': 409,
    'DUPLICATE': 409,
    'INSUFFICIENT_BALANCE': 422,
    'RULE_VIOLATION': 422,
}

# *move to errand.utils*
# class BusinessError(Exception):
#     """业务错误，可由接口层序列化为统一的 JSON 响应。"""

#     def __init__(self, code: str, message: str, fields: dict | None = None):
#         assert code in HTTP_STATUS, f'未知错误码 {code}'
#         super().__init__(message)
#         self.code = code
#         self.message = message
#         self.fields = fields
#         self.http_status = HTTP_STATUS[code]

#     def to_dict(self) -> dict:
#         body = {'code': self.code, 'message': self.message}
#         if self.fields:
#             body['fields'] = self.fields
#         return body
