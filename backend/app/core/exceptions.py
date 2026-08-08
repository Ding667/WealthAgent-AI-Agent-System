"""业务异常 —— route / service 层统一抛出，由全局 handler 捕获为 ApiResponse。"""


class BusinessException(Exception):
    """业务异常：携带 code、message、http_status_code。

    用法:
        raise BusinessException(code=40401, message="user not found", status_code=404)
        raise BusinessException(code=40901, message="user already exists", status_code=409)
    """

    def __init__(self, code: int, message: str, status_code: int = 400):
        self.code = code
        self.message = message
        self.status_code = status_code
