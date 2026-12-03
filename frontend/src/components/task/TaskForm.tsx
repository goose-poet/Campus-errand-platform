import { useMemo, useState, type FormEvent } from 'react';

import type {
  Category,
  CreateTaskPayload,
  PrintColor,
  PrintPaper,
  Urgency,
} from '../../types';
import {
  categoryMeta,
  formatMoney,
  toCents,
  toDatetimeLocal,
} from '../../utils/format';
import { PRINT_LIMITS, PRICE_PER_SHEET_CENTS, estimatePrintPrice } from '../../utils/printPrice';
import Button from '../common/Button';
import Input from '../common/Input';

const CATEGORIES: Category[] = ['food', 'medicine', 'print', 'document', 'other'];

const SELECT_CLASS =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 ' +
  'outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100';

interface ItemRow {
  key: number;
  name: string;
  quantity: string;
  unitPrice: string;
}

interface FormState {
  title: string;
  category: Category;
  pickup: string;
  dropoff: string;
  description: string;
  contactPhone: string;
  reward: string;
  estCost: string;
  deadline: string;
  urgency: Urgency;
  items: ItemRow[];
  pages: string;
  copies: string;
  color: PrintColor;
  duplex: boolean;
  paper: PrintPaper;
}

function initialForm(): FormState {
  return {
    title: '',
    category: 'food',
    pickup: '',
    dropoff: '',
    description: '',
    contactPhone: '',
    reward: '',
    estCost: '',
    // 默认给 3 小时后的截止时间，datetime-local 需要 YYYY-MM-DDTHH:mm
    deadline: toDatetimeLocal(new Date(Date.now() + 3 * 60 * 60 * 1000)),
    urgency: 'normal',
    items: [{ key: 1, name: '', quantity: '1', unitPrice: '' }],
    pages: '10',
    copies: '1',
    color: 'bw',
    duplex: true,
    paper: 'A4',
  };
}

function validate(state: FormState): { payload: CreateTaskPayload | null; errors: string[] } {
  const errors: string[] = [];

  const title = state.title.trim();
  if (title.length < 2 || title.length > 120) errors.push('标题需 2–120 个字符');

  if (!state.pickup.trim()) errors.push('请填写取货地点');
  if (!state.dropoff.trim()) errors.push('请填写送达地点');

  const reward = toCents(state.reward);
  if (!Number.isFinite(reward)) errors.push('悬赏金额格式不正确');
  else if (reward < 100 || reward > 50000) errors.push('悬赏需在 ¥1.00 – ¥500.00 之间');

  if (!state.deadline) errors.push('请选择截止时间');
  else if (new Date(state.deadline).getTime() <= Date.now()) {
    errors.push('截止时间必须晚于当前时间');
  }

  const phone = state.contactPhone.trim();
  if (phone && (phone.length < 8 || phone.length > 20)) errors.push('联系电话需 8–20 位');

  const payload: CreateTaskPayload = {
    title,
    category: state.category,
    pickup_location: state.pickup.trim(),
    dropoff_location: state.dropoff.trim(),
    reward_cents: Number.isFinite(reward) ? reward : 0,
    deadline: state.deadline.length === 16 ? `${state.deadline}:00` : state.deadline,
    urgency: state.urgency,
  };
  if (state.description.trim()) payload.description = state.description.trim();
  if (phone) payload.contact_phone = phone;

  if (state.category === 'print') {
    // 文印单：价格由服务端算，这里算的是同一套公式，两边必须分毫不差。
    // items 不传 —— 后端会用一行「A4 文印」覆盖掉，前端传了反而多一次对不上的风险。
    const pages = Number(state.pages);
    const copies = Number(state.copies);
    const price = estimatePrintPrice(pages, copies, state.color, state.duplex, state.paper);

    if (!Number.isFinite(price)) {
      errors.push('文印参数不合法：页数 1–1000、份数 1–50');
    } else if (price > PRINT_LIMITS.estCostMaxCents) {
      errors.push('文印总价超过 ¥2000.00 上限');
    } else if (Math.floor(price / copies) > PRINT_LIMITS.lineUnitMaxCents) {
      errors.push('每份单价超过 ¥1000.00 上限');
    } else {
      payload.est_cost_cents = price;
      payload.print_pages = pages;
      payload.print_copies = copies;
      payload.print_color = state.color;
      payload.print_duplex = state.duplex;
      payload.print_paper = state.paper;
    }
  } else {
    // 普通单：预算由用户自己填，缺省 0；明细行是附属信息，可以不填。
    const cost = state.estCost.trim() ? toCents(state.estCost) : 0;
    if (!Number.isFinite(cost)) errors.push('预算金额格式不正确');
    else if (cost > 200000) errors.push('预算不能超过 ¥2000.00');
    else payload.est_cost_cents = cost;

    const items = state.items
      .filter((row) => row.name.trim() || row.unitPrice.trim() || row.quantity !== '1')
      .map((row) => ({
        item_name: row.name.trim(),
        quantity: Number(row.quantity),
        unit_price_cents: toCents(row.unitPrice || '0'),
      }));

    const badItem = items.find(
      (item) =>
        !item.item_name ||
        !Number.isInteger(item.quantity) ||
        item.quantity < 1 ||
        item.quantity > 99 ||
        !Number.isFinite(item.unit_price_cents) ||
        item.unit_price_cents < 0 ||
        item.unit_price_cents > PRINT_LIMITS.lineUnitMaxCents,
    );
    if (badItem) {
      errors.push('明细行需填名称，数量 1–99，单价 ¥0 – ¥1000');
    } else if (items.length > 0) {
      payload.items = items;
    }
  }

  return { payload: errors.length > 0 ? null : payload, errors };
}

interface TaskFormProps {
  onSubmit: (payload: CreateTaskPayload) => void;
  submitting: boolean;
}

export default function TaskForm({ onSubmit, submitting }: TaskFormProps) {
  const [form, setForm] = useState<FormState>(initialForm);
  const [errors, setErrors] = useState<string[]>([]);

  const patch = (next: Partial<FormState>) => setForm((prev) => ({ ...prev, ...next }));

  const rewardCents = toCents(form.reward);
  const printPrice = form.category === 'print'
    ? estimatePrintPrice(Number(form.pages), Number(form.copies), form.color, form.duplex, form.paper)
    : Number.NaN;
  const costCents = form.category === 'print'
    ? printPrice
    : form.estCost.trim()
      ? toCents(form.estCost)
      : 0;

  const escrowCents = useMemo(() => {
    if (!Number.isFinite(rewardCents) || !Number.isFinite(costCents)) return Number.NaN;
    return rewardCents + costCents;
  }, [rewardCents, costCents]);

  const pagesNumber = Number(form.pages);
  const copiesNumber = Number(form.copies);
  const sheetsPerCopy = form.duplex ? Math.ceil(pagesNumber / 2) : pagesNumber;
  const totalSheets = Number.isFinite(sheetsPerCopy * copiesNumber)
    ? sheetsPerCopy * copiesNumber
    : 0;

  const updateItem = (key: number, rowPatch: Partial<ItemRow>) =>
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.key === key ? { ...row, ...rowPatch } : row)),
    }));

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const result = validate(form);
    setErrors(result.errors);
    if (result.payload) onSubmit(result.payload);
  };

  return (
    // noValidate：关掉浏览器原生校验气泡，否则「悬赏 0.5」会先被 min=1 拦下，
    // 用户看到的是英文 tooltip 而不是我们自己的中文提示，验收时口径也对不上。
    <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <h2 className="mb-4 text-sm font-semibold text-slate-900">基本信息</h2>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Input
              label="标题"
              required
              value={form.title}
              onValueChange={(value) => patch({ title: value })}
              placeholder="例：帮取西门快递站的包裹"
              maxLength={120}
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="task-category" className="text-sm font-medium text-slate-700">
              分类<span className="ml-0.5 text-rose-500">*</span>
            </label>
            <select
              id="task-category"
              className={SELECT_CLASS}
              value={form.category}
              onChange={(event) => patch({ category: event.target.value as Category })}
            >
              {CATEGORIES.map((item) => (
                <option key={item} value={item}>
                  {categoryMeta[item].icon} {categoryMeta[item].label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="task-urgency" className="text-sm font-medium text-slate-700">
              紧急程度
            </label>
            <select
              id="task-urgency"
              className={SELECT_CLASS}
              value={form.urgency}
              onChange={(event) => patch({ urgency: event.target.value as Urgency })}
            >
              <option value="normal">普通</option>
              <option value="urgent">加急</option>
            </select>
          </div>

          <Input
            label="取货地点"
            required
            value={form.pickup}
            onValueChange={(value) => patch({ pickup: value })}
            placeholder="例：西门菜鸟驿站"
            maxLength={120}
          />
          <Input
            label="送达地点"
            required
            value={form.dropoff}
            onValueChange={(value) => patch({ dropoff: value })}
            placeholder="例：梅园 6 栋 502"
            maxLength={120}
          />

          <Input
            label="悬赏金额（元）"
            required
            type="number"
            value={form.reward}
            onValueChange={(value) => patch({ reward: value })}
            placeholder="5.00"
            min={1}
            max={500}
            step={0.01}
            hint="¥1.00 – ¥500.00，成交后从托管里扣"
          />

          <Input
            label="截止时间"
            required
            type="datetime-local"
            value={form.deadline}
            onValueChange={(value) => patch({ deadline: value })}
            hint="过了这个时间没被选中就自动过期"
          />

          <Input
            label="联系电话"
            value={form.contactPhone}
            onValueChange={(value) => patch({ contactPhone: value })}
            placeholder="选填，仅双方可见"
            maxLength={20}
          />

          <div className="flex flex-col gap-1.5 sm:col-span-2">
            <label htmlFor="task-desc" className="text-sm font-medium text-slate-700">
              备注
            </label>
            <textarea
              id="task-desc"
              value={form.description}
              onChange={(event) => patch({ description: event.target.value })}
              rows={3}
              maxLength={500}
              placeholder="补充说明，比如取件码、口味要求"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm
                outline-none placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            />
          </div>
        </div>
      </section>

      {form.category === 'print' ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <div className="mb-1 flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">文印规格</h2>
            <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-700">
              价格由服务端计算
            </span>
          </div>
          <p className="mb-4 text-xs text-slate-500">
            单价 A4 黑白 ¥0.20 / A4 彩色 ¥0.80 / A3 黑白 ¥0.40 / A3 彩色 ¥1.60（每张），
            双面按每份页数向上取整。
          </p>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input
              label="页数（单份）"
              required
              type="number"
              value={form.pages}
              onValueChange={(value) => patch({ pages: value })}
              min={PRINT_LIMITS.pages.min}
              max={PRINT_LIMITS.pages.max}
              step={1}
            />
            <Input
              label="份数"
              required
              type="number"
              value={form.copies}
              onValueChange={(value) => patch({ copies: value })}
              min={PRINT_LIMITS.copies.min}
              max={PRINT_LIMITS.copies.max}
              step={1}
            />

            <div className="flex flex-col gap-1.5">
              <label htmlFor="print-color" className="text-sm font-medium text-slate-700">
                色彩
              </label>
              <select
                id="print-color"
                className={SELECT_CLASS}
                value={form.color}
                onChange={(event) => patch({ color: event.target.value as PrintColor })}
              >
                <option value="bw">黑白</option>
                <option value="color">彩色</option>
              </select>
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor="print-paper" className="text-sm font-medium text-slate-700">
                纸张
              </label>
              <select
                id="print-paper"
                className={SELECT_CLASS}
                value={form.paper}
                onChange={(event) => patch({ paper: event.target.value as PrintPaper })}
              >
                <option value="A4">A4</option>
                <option value="A3">A3</option>
              </select>
            </div>

            <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={form.duplex}
                onChange={(event) => patch({ duplex: event.target.checked })}
                className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-200"
              />
              双面打印（每份 {Number.isFinite(sheetsPerCopy) ? sheetsPerCopy : '—'} 张）
            </label>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <span className="text-slate-500">
              单价 {formatMoney(PRICE_PER_SHEET_CENTS[form.paper][form.color])} / 张
            </span>
            <span className="text-slate-500">共 {totalSheets} 张</span>
            <span className="ml-auto font-semibold tabular-nums text-slate-900">
              文印费 {formatMoney(printPrice)}
            </span>
          </div>
        </section>
      ) : (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-1 text-sm font-semibold text-slate-900">费用明细</h2>
          <p className="mb-4 text-xs text-slate-500">
            预算用于垫付商品费用，成交后按实际支出多退少补；不垫付可以留空。
          </p>

          <div className="flex flex-col gap-3">
            {form.items.map((row, index) => (
              <div key={row.key} className="grid grid-cols-12 items-end gap-2">
                <div className="col-span-6">
                  <Input
                    label={index === 0 ? '名称' : undefined}
                    value={row.name}
                    onValueChange={(value) => updateItem(row.key, { name: value })}
                    placeholder="例：冰美式 ×1"
                    maxLength={60}
                  />
                </div>
                <div className="col-span-2">
                  <Input
                    label={index === 0 ? '数量' : undefined}
                    type="number"
                    value={row.quantity}
                    onValueChange={(value) => updateItem(row.key, { quantity: value })}
                    min={1}
                    max={99}
                    step={1}
                  />
                </div>
                <div className="col-span-3">
                  <Input
                    label={index === 0 ? '单价（元）' : undefined}
                    type="number"
                    value={row.unitPrice}
                    onValueChange={(value) => updateItem(row.key, { unitPrice: value })}
                    placeholder="0.00"
                    min={0}
                    step={0.01}
                  />
                </div>
                <div className="col-span-1 pb-1">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      setForm((prev) => ({
                        ...prev,
                        items: prev.items.filter((item) => item.key !== row.key),
                      }))
                    }
                    disabled={form.items.length <= 1}
                    aria-label="删除这一行"
                  >
                    ✕
                  </Button>
                </div>
              </div>
            ))}

            <div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() =>
                  setForm((prev) => ({
                    ...prev,
                    items: [
                      ...prev.items,
                      { key: Date.now(), name: '', quantity: '1', unitPrice: '' },
                    ],
                  }))
                }
              >
                + 添加一行
              </Button>
            </div>

            <Input
              label="预算（元）"
              type="number"
              value={form.estCost}
              onValueChange={(value) => patch({ estCost: value })}
              placeholder="0.00"
              min={0}
              max={2000}
              step={0.01}
              hint="需要跑腿员垫付时填写，会一并冻结，收货后按实结算"
            />
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-brand-200 bg-brand-50/60 p-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="text-xs font-medium text-brand-700">发布后立即冻结</div>
            <div className="mt-1 text-2xl font-semibold tabular-nums text-brand-700">
              {formatMoney(escrowCents)}
            </div>
            <div className="mt-1 text-xs text-brand-700/70">
              悬赏 {formatMoney(Number.isFinite(rewardCents) ? rewardCents : Number.NaN)}
              {' + '}
              {form.category === 'print' ? '文印费' : '预算'}{' '}
              {formatMoney(Number.isFinite(costCents) ? costCents : Number.NaN)}
              {' = 托管'}
            </div>
          </div>

          <Button type="submit" loading={submitting} disabled={submitting}>
            发布并冻结
          </Button>
        </div>

        <p className="mt-3 text-xs text-brand-700/70">
          取消订单会全额退回；确认收货后平台抽取成交价的 10% 作为佣金。
        </p>
      </section>

      {errors.length > 0 && (
        <ul className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {errors.map((message) => (
            <li key={message}>· {message}</li>
          ))}
        </ul>
      )}
    </form>
  );
}
