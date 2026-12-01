"""Rebuild a migrated demo database through the seed_demo management command."""

from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from random import Random

from django.contrib.auth.hashers import make_password
from django.core.management.base import CommandError
from django.db import transaction
from faker import Faker

from errand.models import (
    Bid, BidStatus, Category, Dispute, DisputeReason, DisputeStatus, Review, Role,
    RunnerStatus, Task, TaskItem, TaskLog, TaskStatus, TxKind, Urgency, User, WalletTx,
)


STATUS_COUNTS = {
    TaskStatus.OPEN: 125,
    TaskStatus.MATCHED: 60,
    TaskStatus.PURCHASING: 50,
    TaskStatus.DELIVERING: 50,
    TaskStatus.COMPLETED: 140,
    TaskStatus.CANCELLED: 30,
    TaskStatus.EXPIRED: 30,
    TaskStatus.DISPUTED: 15,
}
FULFILMENT = (TaskStatus.MATCHED, TaskStatus.PURCHASING, TaskStatus.DELIVERING)
STEP_MINUTES = {
    TaskStatus.MATCHED: 12, TaskStatus.PURCHASING: 28, TaskStatus.DELIVERING: 49,
    TaskStatus.DISPUTED: 70, TaskStatus.COMPLETED: 98, TaskStatus.CANCELLED: 98,
    TaskStatus.EXPIRED: 181,
}
ITEM_NAMES = {
    Category.FOOD: ('盒饭', '豆浆', '水果'),
    Category.MEDICINE: ('医用口罩', '创可贴', '生理盐水'),
    Category.DOCUMENT: ('文件袋', '材料复印件', '档案封套'),
    Category.OTHER: ('文具', '充电线', '快递包装'),
}


def _accounts(anchor):
    fake = Faker('zh_CN')
    fake.seed_instance(42)
    names = ['admin', 'platform', 'student01', 'runner01', 'runner02', 'runner03']
    names += [f'u{i:02}' for i in range(1, 35)]
    users = []
    for pk, name in enumerate(names, 1):
        is_admin = name == 'admin'
        password = 'admin123' if is_admin else '123456'
        # These salts are deterministic only for the public demo credentials.
        encoded = '!' if name == 'platform' else make_password(password, salt=f'CampusErrandDemoSeed42{name}')
        runner_status = RunnerStatus.UNVERIFIED
        if 4 <= pk <= 16:
            runner_status = RunnerStatus.APPROVED
        elif pk in (17, 18):
            runner_status = RunnerStatus.PENDING if pk == 17 else RunnerStatus.SUSPENDED
        users.append(User(
            id=pk, username=name, email=f'{name}@campus.example', first_name=fake.name(),
            phone=f'1990000{pk:04}', password=encoded, date_joined=anchor - timedelta(days=70),
            role=Role.ADMIN if pk <= 2 else Role.MEMBER, runner_status=runner_status,
            is_active=name != 'platform', is_staff=is_admin, is_superuser=is_admin,
            credit_score=82 if name == 'runner02' else 100,
        ))
    return users


def _path(status, verdict):
    if verdict:
        steps = (*FULFILMENT, TaskStatus.DISPUTED)
        return steps if status == TaskStatus.DISPUTED else (*steps, status)
    if status in FULFILMENT:
        return FULFILMENT[:FULFILMENT.index(status) + 1]
    if status == TaskStatus.COMPLETED:
        return (*FULFILMENT, status)
    return () if status == TaskStatus.OPEN else (status,)


def _wallet_rows(users, events, anchor, rng):
    net = defaultdict(int)
    funding_needed = defaultdict(int)
    for _, user_id, _, _, delta in sorted(events):
        net[user_id] += delta
        funding_needed[user_id] = max(funding_needed[user_id], -net[user_id])

    members = [user for user in users if user.role == Role.MEMBER]
    payments, extra = divmod(1500 - len(events), len(members))
    for index, user in enumerate(members):
        count = payments + (index < extra)
        total = funding_needed[user.pk] + rng.randint(12000, 34000)
        if user.username == 'student01':
            total = 150000 - net[user.pk]
        amount, remainder = divmod(total, count)
        for payment in range(count):
            when = anchor - timedelta(days=31 + count - payment, minutes=user.pk)
            events.append((when, user.pk, None, TxKind.TOPUP, amount + (payment < remainder)))

    balances = defaultdict(int)
    rows = []
    for when, user_id, task_id, kind, delta in sorted(events):
        balances[user_id] += delta
        if balances[user_id] < 0:
            raise ValueError(f'Demo wallet {user_id} would go negative.')
        rows.append(WalletTx(
            user_id=user_id, task_id=task_id, kind=kind, amount_cents=delta,
            balance_after_cents=balances[user_id], created_at=when,
        ))
    for user in users:
        user.balance_cents = balances[user.pk]
    return rows


def _historical_rows(data):
    for pk, row in enumerate(data, 1):
        row.pk = pk
        # Django fixtures use raw saves so historical auto_now_add values survive insertion.
        row.save_base(raw=True, force_insert=True)


@transaction.atomic
def seed_demo(reference, *, reset=False):
    if User.objects.exists():
        if not reset:
            raise CommandError('Database contains users. Use a dedicated demo database or explicitly pass --reset.')
        for model in (Dispute, Review, WalletTx, TaskLog, Bid, TaskItem, Task, User):
            model.objects.all().delete()

    anchor = datetime.combine(reference, time(), tzinfo=timezone.utc)
    rng = Random(42)
    users = _accounts(anchor)
    admin, platform, student, runner_one, runner_two = users[:5]
    runners = [user for user in users if user.runner_status == RunnerStatus.APPROVED]
    requesters = [student, *users[16:]]

    statuses = [status for status, count in STATUS_COUNTS.items() for _ in range(count)]
    rng.shuffle(statuses)
    orders_by_status = defaultdict(list)
    for pk, status in enumerate(statuses, 1):
        orders_by_status[status].append(pk)
    completed_ids = orders_by_status[TaskStatus.COMPLETED]
    verdicts = dict.fromkeys(orders_by_status[TaskStatus.DISPUTED], DisputeStatus.OPEN)
    verdicts.update(dict.fromkeys(rng.sample(completed_ids, 15), DisputeStatus.RELEASED))
    verdicts.update(dict.fromkeys(rng.sample(orders_by_status[TaskStatus.CANCELLED], 10), DisputeStatus.REFUNDED))
    print_ids = set(rng.sample(range(1, 501), 120))
    extra_items = set(rng.sample([pk for pk in range(1, 501) if pk not in print_ids], 300))
    zero_candidates = [
        pk for pk in range(1, 501)
        if TaskStatus.MATCHED not in _path(statuses[pk - 1], verdicts.get(pk))
    ]
    no_bids = set(rng.sample(zero_candidates, 40))
    three_bids = rng.sample([pk for pk in range(1, 501) if pk not in no_bids], 200)
    four_bids = set(rng.sample(three_bids, 80))
    three_bids = set(three_bids)
    demo_winners = dict.fromkeys(completed_ids[:40], runner_one)
    demo_winners.update(dict.fromkeys(completed_ids[40:65], runner_two))

    tasks, items, bids, logs, reviews, disputes, events = [], [], [], [], [], [], []
    for pk, status in enumerate(statuses, 1):
        verdict = verdicts.get(pk)
        steps = _path(status, verdict)
        requester = student if pk % 11 == 0 else rng.choice(requesters)
        winner = None
        if TaskStatus.MATCHED in steps:
            winner = demo_winners[pk] if pk in demo_winners else rng.choice(runners[2:] if status == TaskStatus.COMPLETED else runners)
        created = anchor - timedelta(days=1 + pk % 29, hours=rng.randrange(24), minutes=rng.randrange(60))
        if status == TaskStatus.OPEN and pk % 3 == 0:
            created = anchor
        elif status in (TaskStatus.OPEN, *FULFILMENT, TaskStatus.DISPUTED):
            created = anchor - timedelta(hours=rng.randint(4, 36), minutes=rng.randrange(60))
        timestamps = {step: created + timedelta(minutes=STEP_MINUTES[step]) for step in steps}
        deadline = created + timedelta(minutes=180)
        if status in (TaskStatus.OPEN, *FULFILMENT, TaskStatus.DISPUTED):
            deadline = anchor + timedelta(hours=rng.randint(26, 48))
        elif status == TaskStatus.COMPLETED and pk % 5 == 0:
            deadline = created + timedelta(minutes=85)

        is_print = pk in print_ids
        category = Category.PRINT if is_print else rng.choice(tuple(ITEM_NAMES))
        print_fields = {}
        if is_print:
            pages, copies = rng.randint(3, 64), rng.randint(1, 4)
            color, paper, duplex = rng.choice(('bw', 'color')), rng.choice(('A4', 'A3')), rng.choice((True, False))
            sheets = (pages + 1) // 2 if duplex else pages
            per_copy = sheets * (20 if color == 'bw' else 80) * (2 if paper == 'A3' else 1)
            print_fields = dict(print_pages=pages, print_copies=copies, print_color=color,
                                print_duplex=duplex, print_paper=paper, print_price_cents=per_copy * copies)
            lines = [(f'{paper} 文印', copies, per_copy)]
        else:
            lines = [(name, rng.randint(1, 2), rng.randint(100, 900))
                     for name in rng.sample(ITEM_NAMES[category], 1 + (pk in extra_items))]
        estimate = sum(quantity * price for _, quantity, price in lines)
        reward = rng.randint(4, 18) * 100
        task = Task(
            id=pk, requester=requester, runner=winner, title=f'{lines[0][0]}代办 #{pk:03}',
            description='请按订单明细确认数量，完成后在约定地点交接。', category=category,
            pickup_location=rng.choice(('北区食堂', '图书馆', '校园服务中心', '教学楼 A 座')),
            dropoff_location=rng.choice(('宿舍东门', '宿舍西门', '教学楼 B 座')),
            contact_phone=requester.phone, reward_cents=reward, est_cost_cents=estimate,
            deadline=deadline, urgency=Urgency.URGENT if pk % 6 == 0 else Urgency.NORMAL,
            status=status, version=len(steps), created_at=created,
            accepted_at=timestamps.get(TaskStatus.MATCHED), completed_at=timestamps.get(TaskStatus.COMPLETED),
            cancelled_at=timestamps.get(TaskStatus.CANCELLED), **print_fields,
        )
        tasks.append(task)
        for name, quantity, price in lines:
            items.append(TaskItem(id=len(items) + 1, task=task, item_name=name, quantity=quantity, unit_price_cents=price))

        bid_count = 0 if pk in no_bids else 2 + (pk in three_bids) + (pk in four_bids)
        bidders = [winner] if winner else []
        bidders += rng.sample([user for user in runners if user != winner], bid_count - len(bidders))
        fee = reward
        for index, bidder in enumerate(bidders, 1):
            is_winner = bidder == winner
            quote = reward - (100 if (index + pk) % 2 == 0 else 0)
            bid_status = BidStatus.PENDING
            if is_winner:
                bid_status = BidStatus.ACCEPTED
                fee = quote
            elif winner or status in (TaskStatus.CANCELLED, TaskStatus.EXPIRED):
                bid_status = BidStatus.REJECTED
            bids.append(Bid(task=task, runner=bidder, quoted_fee_cents=quote, eta_minutes=rng.randint(15, 120),
                            status=bid_status, created_at=created + timedelta(minutes=index)))

        logs.append(TaskLog(task=task, actor=requester, to_status=TaskStatus.OPEN, created_at=created))
        previous = TaskStatus.OPEN
        for step in steps:
            actor = requester
            if step in (TaskStatus.PURCHASING, TaskStatus.DELIVERING):
                actor = winner
            elif step == TaskStatus.EXPIRED or previous == TaskStatus.DISPUTED:
                actor = admin
            logs.append(TaskLog(task=task, actor=actor, from_status=previous, to_status=step, created_at=timestamps[step]))
            previous = step

        events.append((created, requester.pk, pk, TxKind.ESCROW_FREEZE, -task.escrow_cents))
        if status == TaskStatus.COMPLETED:
            finished = task.completed_at
            commission = fee * 10 // 100
            events.extend(((finished, winner.pk, pk, TxKind.ESCROW_RELEASE_IN, estimate + fee - commission),
                           (finished, platform.pk, pk, TxKind.COMMISSION, commission)))
            if reward > fee:
                events.append((finished, requester.pk, pk, TxKind.REFUND, reward - fee))
            if winner == runner_one:
                rating = 4 if winner.completed_orders < 8 else 5
            elif winner == runner_two:
                rating = 2 if winner.completed_orders < 3 else rng.randint(3, 5)
            else:
                rating = rng.choices((1, 2, 3, 4, 5), weights=(1, 2, 4, 7, 10), k=1)[0]
            winner.completed_orders += 1
            winner.rating_count += 1
            winner.rating_sum += rating
            winner.credit_score += 1 - 5 * (rating <= 2)
            reviews.append(Review(task=task, reviewer=requester, reviewee=winner, rating=rating,
                                  created_at=finished + timedelta(minutes=30)))
        elif status in (TaskStatus.CANCELLED, TaskStatus.EXPIRED):
            events.append((timestamps[status], requester.pk, pk, TxKind.REFUND, task.escrow_cents))

        if verdict:
            handled = status != TaskStatus.DISPUTED
            disputes.append(Dispute(
                task=task, opened_by=requester, reason=DisputeReason.values[len(disputes) % len(DisputeReason.values)],
                description='交接情况需要核实，请查看当事人提供的订单记录。', status=verdict,
                created_at=timestamps[TaskStatus.DISPUTED], resolved_at=timestamps[status] if handled else None,
                handler=admin if handled else None, resolution_note='已核对订单时间线并按裁决结算。' if handled else None,
            ))

    wallet = _wallet_rows(users, events, anchor, rng)
    User.objects.bulk_create(users)
    _historical_rows(tasks)
    TaskItem.objects.bulk_create(items)
    for records in (bids, logs, wallet, reviews, disputes):
        _historical_rows(records)
    return {name: len(rows) for name, rows in (
        ('users', users), ('tasks', tasks), ('items', items), ('bids', bids), ('logs', logs),
        ('wallet_transactions', wallet), ('reviews', reviews), ('disputes', disputes),
    )}
