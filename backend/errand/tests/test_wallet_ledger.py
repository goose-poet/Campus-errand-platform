"""钱包服务、资金对账和并发建单回滚测试。"""

import itertools
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.db import connection, transaction
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.utils import timezone

# from errand.exceptions import BusinessError
from errand.utils import BusinessError
from errand.models import Bid, Task, User, WalletTx
from errand.services import wallet_service as ws
from errand.services.wallet_service import Settlement, local_day_start_utc, split_settlement


def make_user(username, role='member', **kw):
    """创建零余额测试账户。初始资金由 fund 写入流水。"""
    return User.objects.create(username=username, email=f'{username}@test.edu.cn', role=role, **kw)


def fund(user, cents):
    """测试用入金：走 _post 写一条 topup 流水，保证余额和流水一致（不受每日限额约束）。"""
    with transaction.atomic():
        ws._post(user, cents, ws.KIND_TOPUP)
    user.refresh_from_db()


def make_task(requester, reward=1000, est=2000, status='open', **kw):
    """创建一张订单（不冻结资金）。默认悬赏 10 元、预算 20 元、截止 1 小时后、状态 open。"""
    return Task.objects.create(
        requester=requester,
        title='帮我带一份午饭',
        category='food',
        pickup_location='一食堂',
        dropoff_location='西区 3 号楼',
        reward_cents=reward,
        est_cost_cents=est,
        deadline=timezone.now() + timedelta(hours=1),
        status=status,
        **kw,
    )


def place_order(requester, reward=1000, est=2000):
    """模拟 C8，在同一事务内建单并冻结悬赏与预算。"""
    with transaction.atomic():
        task = make_task(requester, reward, est)
        ws.freeze(requester, task, reward + est)
    return task


def match(task, runner, quoted=None):
    """为钱包放款测试准备一张已选中投标且状态为 completed 的订单。"""
    Bid.objects.create(
        task=task, runner=runner, eta_minutes=30, quoted_fee_cents=quoted, status='accepted'
    )
    Task.objects.filter(pk=task.pk).update(
        runner=runner, status='completed', accepted_at=timezone.now(), completed_at=timezone.now()
    )
    task.refresh_from_db()
    return task


class WalletBase(TestCase):
    """准备分账账户、带初始余额的需求方和已认证跑腿员。"""

    def setUp(self):
        self.platform, _ = User.objects.get_or_create(
            username=ws.PLATFORM_USERNAME,
            # defaults={'email': 'platform@test.edu.cn', 'role': 'system'},
            defaults={'email': 'platform@test.edu.cn', 'role': 'admin'},
        )
        self.alice = make_user('student01')
        self.bob = make_user('runner01', runner_status='approved')
        fund(self.alice, 150_000)

    def assertBusiness(self, code, fn, *a, **kw):
        """断言调用 fn(*a, **kw) 会抛出指定错误码的 BusinessError，并返回该异常供进一步检查。"""
        with self.assertRaises(BusinessError) as cm:
            fn(*a, **kw)
        self.assertEqual(cm.exception.code, code, cm.exception.message)
        return cm.exception

    def balance(self, u):
        """从数据库重新读出用户最新余额（避免拿到内存里的旧值）。"""
        u.refresh_from_db()
        return u.balance_cents

    def assertLedgerClean(self):
        """一次性跑完三项对账检查，任何一项不过就失败。每个综合场景最后都应调用它。"""
        self.assertEqual(ws.reconcile_mismatches(), [], 'Q5 对账应为 0 行')
        self.assertEqual(ws.escrow_mismatches(), [], '逐单托管应与订单状态一致')
        self.assertEqual(ws.ledger_conservation_gap(), 0, '全局守恒应为 0')


class SplitSettlementTests(SimpleTestCase):
    """测试分账算法 split_settlement。"""

    def test_full_reward(self):
        """按悬赏结算：托管 30 元，垫付 20 元，跑腿费 10 元 → 跑腿员 29 元、平台 1 元、退回 0。"""

        self.assertEqual(split_settlement(3000, 2000, 1000), Settlement(2900, 100, 0))

    def test_quoted_lower_than_reward(self):
        """报价低于悬赏：跑腿费 8 元 → 佣金 0.8 元，跑腿员 27.2 元，多出的 2 元退回需求方。"""

        self.assertEqual(split_settlement(3000, 2000, 800), Settlement(2720, 80, 200))

    def test_commission_rounds_down_remainder_goes_to_runner(self):
        """取整规则：11.55 元的 10% 是 1.155 元，佣金向下取整为 1.15 元，零头归跑腿员。"""
        s = split_settlement(1155, 0, 1155)
        self.assertEqual((s.commission, s.runner_in), (115, 1040))

    def test_conservation_over_grid(self):
        """网格枚举上千种金额组合，每一种都必须满足：三方之和 = 托管额，且没有负数、没有小数。"""

        for est, fee, extra in itertools.product(
            range(0, 3001, 137), range(100, 5001, 211), (0, 1, 99)
        ):
            total = est + fee + extra
            s = split_settlement(total, est, fee)
            self.assertEqual(s.total, total)
            self.assertGreater(s.runner_in, 0)

            self.assertTrue(
                all(
                    isinstance(x, int) and x >= 0
                    for x in (s.runner_in, s.commission, s.refund_back)
                )
            )

    def test_rejects_bad_input(self):
        """非法输入必须报错：分出去的比托管多、负数、小数。"""
        for args in [(1000, 600, 600), (-1, 0, 0), (1000, 0, 10.5)]:
            with self.assertRaises(ValueError):
                split_settlement(*args)


class LocalDayTests(SimpleTestCase):
    """测试"北京时间今天 0 点"的换算。"""

    def test_just_before_beijing_midnight(self):
        """UTC 22 日 15:59 = 北京 22 日 23:59，还属于 22 日 → 当天起点是 UTC 21 日 16:00。"""
        now = datetime(2026, 11, 22, 15, 59, tzinfo=UTC)
        self.assertEqual(local_day_start_utc(now), datetime(2026, 11, 21, 16, 0, tzinfo=UTC))

    def test_at_beijing_midnight(self):
        """UTC 22 日 16:00 = 北京 23 日 00:00，已经是新的一天 → 当天起点就是它自己。"""
        now = datetime(2026, 11, 22, 16, 0, tzinfo=UTC)
        self.assertEqual(local_day_start_utc(now), datetime(2026, 11, 22, 16, 0, tzinfo=UTC))

    def test_naive_rejected(self):
        """不带时区的时间无法判断是哪里的时间，必须拒绝。"""
        with self.assertRaises(ValueError):
            local_day_start_utc(datetime(2026, 11, 22))


class FreezeTests(WalletBase):
    """测试下单冻结。"""

    def test_freeze_deducts_and_snapshots(self):
        """冻结 30 元：余额从 1500 变成 1470，写一条 -3000 的冻结流水，快照余额正确，该单托管 3000。"""
        t = make_task(self.alice)
        with transaction.atomic():
            bal = ws.freeze(self.alice, t, 3000)
        self.assertEqual(bal, 147_000)
        self.assertEqual(self.alice.balance_cents, 147_000)
        tx = WalletTx.objects.get(task=t)
        self.assertEqual(
            (tx.kind, tx.amount_cents, tx.balance_after_cents), (ws.KIND_FREEZE, -3000, 147_000)
        )
        self.assertEqual(ws.escrow_outstanding(t), 3000)

    def test_insufficient_leaves_no_trace(self):
        """余额不足：报 INSUFFICIENT_BALANCE，余额不变，流水一条都不多。"""
        t = make_task(self.alice)
        before = WalletTx.objects.count()
        self.assertBusiness('INSUFFICIENT_BALANCE', ws.freeze, self.alice, t, 150_001)
        self.assertEqual(self.balance(self.alice), 150_000)
        self.assertEqual(WalletTx.objects.count(), before)

    def test_can_freeze_exact_balance(self):
        """边界：刚好把余额扣到 0 是允许的。"""
        t = make_task(self.alice, reward=50_000, est=100_000)
        ws.freeze(self.alice, t, 150_000)
        self.assertEqual(self.balance(self.alice), 0)

    def test_rejects_non_positive(self):
        """金额校验：0、负数、小数、布尔值、字符串都必须报 VALIDATION_ERROR。"""
        t = make_task(self.alice)
        for bad in (0, -1, 1.5, True, '100'):
            self.assertBusiness('VALIDATION_ERROR', ws.freeze, self.alice, t, bad)

    def test_post_rejects_zero_delta(self):
        """记账入口本身拒绝 0 金额（对应表约束 amount_cents <> 0）。"""
        with self.assertRaises(ValueError), transaction.atomic():
            ws._post(self.alice, 0, ws.KIND_TOPUP)


class RefundTests(WalletBase):
    """测试退款。"""

    def test_refund_escrow_returns_everything(self):
        """全额退款：退回 30 元，余额恢复 1500，该单托管清零。"""
        t = place_order(self.alice)
        self.assertEqual(ws.refund_escrow(t), 3000)
        self.assertEqual(self.balance(self.alice), 150_000)
        self.assertEqual(ws.escrow_outstanding(t), 0)

    def test_second_refund_is_rejected(self):
        """同一单退第二次必须被拒绝，余额不会多出来。"""
        t = place_order(self.alice)
        ws.refund_escrow(t)
        self.assertBusiness('INVALID_STATE', ws.refund_escrow, t)
        self.assertEqual(self.balance(self.alice), 150_000)

    def test_refund_cannot_exceed_escrow(self):
        """退款额比剩余托管多 1 分也不行。"""
        t = place_order(self.alice)
        self.assertBusiness('INVALID_STATE', ws.refund, self.alice, t, 3001)

    def test_cancel_flow_ledger_clean(self):
        """模拟完整取消流程（改状态 + 退款），之后三项对账全过。"""
        t = place_order(self.alice)
        with transaction.atomic():
            Task.objects.filter(pk=t.pk).update(status='cancelled', cancelled_at=timezone.now())
            ws.refund_escrow(t)
        self.assertLedgerClean()


class ReleaseTests(WalletBase):
    """测试完成分账。"""

    def test_release_full_reward(self):
        """按悬赏结算：跑腿员 29 元、平台 1 元、需求方不退；之后对账全过。"""
        t = match(place_order(self.alice), self.bob)
        self.assertEqual(ws.release(t), {'runner_in': 2900, 'commission': 100, 'refund_back': 0})
        self.assertEqual(self.balance(self.bob), 2900)
        self.assertEqual(self.balance(self.platform), 100)
        self.assertEqual(self.balance(self.alice), 147_000)
        self.assertLedgerClean()

    def test_release_with_lower_quote_refunds_difference(self):
        """报价 8 元：多冻结的 2 元在完成时退回需求方。"""
        t = match(place_order(self.alice), self.bob, quoted=800)
        self.assertEqual(ws.release(t), {'runner_in': 2720, 'commission': 80, 'refund_back': 200})
        self.assertEqual(self.balance(self.alice), 147_200)
        self.assertLedgerClean()

    def test_three_parties_sum_to_frozen(self):
        """用不整齐的金额再验一次：三方之和 = 冻结额。"""
        t = match(place_order(self.alice, reward=1234, est=567), self.bob, quoted=999)
        r = ws.release(t)
        self.assertEqual(sum(r.values()), 1234 + 567)

    def test_release_omits_zero_value_entries(self):
        task = match(place_order(self.alice, est=0), self.bob)

        # 将零额分账测试与 C11 尚待确认的报价下限解耦。
        with patch.object(ws, '_actual_fee', return_value=0):
            result = ws.release(task)

        self.assertEqual(result, {'runner_in': 0, 'commission': 0, 'refund_back': 1000})
        kinds = list(WalletTx.objects.filter(task=task).values_list('kind', flat=True))
        self.assertCountEqual(kinds, [ws.KIND_FREEZE, ws.KIND_REFUND])
        self.assertEqual(self.balance(self.bob), 0)
        self.assertLedgerClean()

    def test_platform_lookup_failure_rolls_back_runner_credit(self):
        task = place_order(self.alice)
        with (
            patch.object(ws, '_platform_user_id', side_effect=RuntimeError('缺少平台账户')),
            self.assertRaisesRegex(RuntimeError, '缺少平台账户'),
            transaction.atomic(),
        ):
            ws.release(match(task, self.bob))

        task.refresh_from_db()
        self.assertEqual(task.status, 'open')
        self.assertEqual(self.balance(self.bob), 0)
        self.assertEqual(
            list(WalletTx.objects.filter(task=task).values_list('kind', flat=True)),
            [ws.KIND_FREEZE],
        )
        self.assertLedgerClean()

    def test_double_release_rejected(self):
        """同一单结算第二次必须被拒绝，跑腿员不会拿双份。"""
        t = match(place_order(self.alice), self.bob)
        ws.release(t)
        self.assertBusiness('INVALID_STATE', ws.release, t)
        self.assertEqual(self.balance(self.bob), 2900)

    def test_release_after_refund_rejected(self):
        """已经退款的订单不能再结算。"""
        t = place_order(self.alice)
        ws.refund_escrow(t)
        t = match(t, self.bob)
        self.assertBusiness('INVALID_STATE', ws.release, t)

    def test_release_without_runner_rejected(self):
        """没有接单者的订单不能结算。"""
        t = place_order(self.alice)
        self.assertBusiness('INVALID_STATE', ws.release, t)


class TopupTests(WalletBase):
    """测试充值及每日限额。"""

    def setUp(self):
        """在基类准备的数据之上，把 alice 的初始入金挪到两天前，让它不占用"今天"的额度。"""
        super().setUp()
        WalletTx.objects.filter(user=self.alice, kind=ws.KIND_TOPUP).update(
            created_at=timezone.now() - timedelta(days=2)
        )

    def test_topup_returns_summary(self):
        """充值 100 元：返回的汇总里余额是 1600 元，且正好有 4 个字段。"""
        s = ws.topup(self.alice, 10_000)
        self.assertEqual(s['balance_cents'], 160_000)
        self.assertEqual(set(s), {'balance_cents', 'escrow_cents', 'income_cents', 'expense_cents'})

    def test_single_amount_bounds(self):
        """单笔范围：0.99 元、5000.01 元被拒；正好 5000 元允许。"""
        self.assertBusiness('VALIDATION_ERROR', ws.topup, self.alice, 99)
        self.assertBusiness('VALIDATION_ERROR', ws.topup, self.alice, 500_001)
        ws.topup(self.alice, 500_000)

    def test_daily_limit(self):
        """日限额：3000 + 2000 = 5000 元正好允许，再充 1 元被拒，提示剩余 0.00 元。"""
        ws.topup(self.alice, 300_000)
        ws.topup(self.alice, 200_000)
        e = self.assertBusiness('RULE_VIOLATION', ws.topup, self.alice, 100)
        self.assertIn('0.00', e.message)
        self.assertEqual(self.balance(self.alice), 650_000)

    def test_yesterday_does_not_count(self):
        """昨天充满 5000 元，今天还能再充 5000 元。"""
        ws.topup(self.alice, 500_000)
        WalletTx.objects.filter(user=self.alice, kind=ws.KIND_TOPUP).update(
            created_at=timezone.now() - timedelta(days=1, hours=1)
        )
        ws.topup(self.alice, 500_000)


class SummaryTests(WalletBase):
    """测试钱包汇总的 4 个数字。"""

    def test_summary_numbers(self):
        """三张订单（完成 / 进行中 / 取消）混在一起后，各方汇总与手算结果一致。"""
        done = match(place_order(self.alice), self.bob, quoted=800)
        ws.release(done)
        place_order(self.alice, reward=500, est=0)
        cancelled = place_order(self.alice, reward=700, est=300)
        Task.objects.filter(pk=cancelled.pk).update(status='cancelled', cancelled_at=timezone.now())
        ws.refund_escrow(cancelled)

        a = ws.summary(self.alice)
        self.assertEqual(a['escrow_cents'], 500)
        self.assertEqual(a['expense_cents'], 2800)
        self.assertEqual(a['balance_cents'], 150_000 - 2800 - 500)

        b = ws.summary(self.bob)
        self.assertEqual((b['income_cents'], b['escrow_cents'], b['expense_cents']), (2720, 0, 0))
        self.assertEqual(ws.summary(self.platform)['income_cents'], 80)
        self.assertLedgerClean()


class LedgerIntegrityTests(WalletBase):
    """测试对账检查本身：正常时全过，出问题时能抓到。"""

    def test_mixed_scenario_is_clean(self):
        """5 张订单轮流走"完成 / 取消 / 进行中"三种结局，最后三项对账全过。"""
        for i in range(5):
            t = place_order(self.alice, reward=1000 + i * 100, est=i * 500)
            if i % 3 == 0:
                ws.release(match(t, self.bob, quoted=900 if i else None))
            elif i % 3 == 1:
                Task.objects.filter(pk=t.pk).update(status='cancelled', cancelled_at=timezone.now())
                ws.refund_escrow(t)

        self.assertLedgerClean()

    def test_checks_catch_missing_refund(self):
        """反例：取消了却没退款 —— 证明检查不是恒等式。"""
        t = place_order(self.alice)
        Task.objects.filter(pk=t.pk).update(status='cancelled', cancelled_at=timezone.now())
        self.assertEqual(len(ws.escrow_mismatches()), 1)
        self.assertEqual(ws.ledger_conservation_gap(), -3000)

    def test_checks_catch_balance_tampering(self):
        """反例：有人绕过 _post 直接改余额，Q5 对账能抓到。"""
        User.objects.filter(pk=self.alice.pk).update(balance_cents=1)
        self.assertEqual(len(ws.reconcile_mismatches()), 1)


class ConcurrentFreezeTests(TransactionTestCase):
    """验证 10 个并发建单事务中只有一个能冻结余额并提交。"""

    THREADS = 10

    def setUp(self):
        if connection.vendor == 'sqlite' and connection.is_in_memory_db():
            self.skipTest('需要文件型测试库，见模块说明')
        self.alice = make_user('student01')
        fund(self.alice, 3000)

    def test_only_one_freeze_wins(self):
        """余额不足的 9 个事务全部回滚，且成功订单的托管与流水一致。"""
        barrier = threading.Barrier(self.THREADS, timeout=10)
        requester_id = self.alice.pk

        def worker(_attempt):
            try:
                barrier.wait()
                requester = User.objects.get(pk=requester_id)
                place_order(requester)
                return 'ok'
            except BusinessError as exc:
                return exc.code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=self.THREADS) as executor:
            results = list(executor.map(worker, range(self.THREADS)))

        self.assertCountEqual(results, ['ok'] + ['INSUFFICIENT_BALANCE'] * (self.THREADS - 1))
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.balance_cents, 0)

        orders = Task.objects.filter(requester_id=requester_id)
        self.assertEqual(orders.count(), 1)
        order = orders.get()
        freezes = WalletTx.objects.filter(user_id=requester_id, kind=ws.KIND_FREEZE)
        self.assertEqual(freezes.count(), 1)
        freeze = freezes.get()
        self.assertEqual(
            (freeze.task_id, freeze.amount_cents, freeze.balance_after_cents), (order.pk, -3000, 0)
        )
        self.assertEqual(ws.reconcile_mismatches(), [])
        self.assertEqual(ws.escrow_mismatches(), [])
        self.assertEqual(ws.ledger_conservation_gap(), 0)
