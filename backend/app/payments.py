'''코인 충전 결제 공급자

- 서비스 코드는 `PaymentProvider` 인터페이스만 사용하고, 실제 결제 대행사(PG) 연동은 구현체로 추가
- 현재 구현: 개발용 모의 결제(MockPaymentProvider)만 있음. 실제 돈이 오가지 않음
- 운영 환경(APP_ENV=production)에서는 모의 결제를 막음
'''

from dataclasses import dataclass
from typing import Protocol

from app.config import get_settings


@dataclass(frozen=True)
class PaymentResult:
    ok: bool
    provider_payment_key: str
    message: str = ''


class PaymentProvider(Protocol):
    name: str

    def confirm(self, order_id: str, payment_key: str, amount_krw: int) -> PaymentResult:
        '''결제 대행사에 승인 요청. 금액은 서버에 저장한 주문 금액을 넘김'''
        ...


class MockPaymentProvider:
    '''개발용 모의 결제: payment_key가 mock_로 시작하면 승인'''

    name = 'mock'

    def confirm(self, order_id: str, payment_key: str, amount_krw: int) -> PaymentResult:
        if not payment_key.startswith('mock_'):
            return PaymentResult(ok=False, provider_payment_key=payment_key, message='모의 결제 키 형식이 아님')
        return PaymentResult(ok=True, provider_payment_key=payment_key)


def get_payment_provider() -> PaymentProvider:
    settings = get_settings()
    if settings.payment_provider == 'mock':
        if settings.app_env == 'production':
            raise RuntimeError('운영 환경에서는 모의 결제를 사용할 수 없음')
        return MockPaymentProvider()
    raise RuntimeError(f'지원하지 않는 결제 공급자: {settings.payment_provider}')
