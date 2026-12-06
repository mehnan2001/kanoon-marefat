from payments.gateways import BaseGateway, GatewaySession, VerifiedPayment


class FakeGateway(BaseGateway):
    def start(self, *, amount, callback_url, payment_id):
        return GatewaySession(authority=f'test-{payment_id}', redirect_url='https://gateway.example/pay')

    def verify(self, *, authority, amount):
        return VerifiedPayment(authority=authority, amount=amount, reference='verified-by-test-provider')


class WrongAmountGateway(FakeGateway):
    def verify(self, *, authority, amount):
        return VerifiedPayment(authority=authority, amount=amount + 1, reference='wrong')
