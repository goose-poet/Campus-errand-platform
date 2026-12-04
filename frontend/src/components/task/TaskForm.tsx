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
  if (title.length < 2 || title.length > 120) errors.push('Title must be 2–120 characters');

  if (!state.pickup.trim()) errors.push('Enter the pickup address');
  if (!state.dropoff.trim()) errors.push('Enter the delivery address');

  const reward = toCents(state.reward);
  if (!Number.isFinite(reward)) errors.push('Invalid reward amount');
  else if (reward < 100 || reward > 50000) errors.push('Reward must be between ¥1.00 and ¥500.00');

  if (!state.deadline) errors.push('Pick a deadline');
  else if (new Date(state.deadline).getTime() <= Date.now()) {
    errors.push('Deadline must be in the future');
  }

  const phone = state.contactPhone.trim();
  if (phone && (phone.length < 8 || phone.length > 20)) errors.push('Contact phone must be 8–20 digits');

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
      errors.push('Invalid print settings: pages 1–1000, copies 1–50');
    } else if (price > PRINT_LIMITS.estCostMaxCents) {
      errors.push('Print total exceeds the ¥2000.00 limit');
    } else if (Math.floor(price / copies) > PRINT_LIMITS.lineUnitMaxCents) {
      errors.push('Unit price exceeds the ¥1000.00 limit');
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
    if (!Number.isFinite(cost)) errors.push('Invalid budget amount');
    else if (cost > 200000) errors.push('Budget cannot exceed ¥2000.00');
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
      errors.push('Each line needs a name, quantity 1–99, unit price ¥0–¥1000');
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
        <h2 className="mb-4 text-sm font-semibold text-slate-900">Basics</h2>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Input
              label="Title"
              required
              value={form.title}
              onValueChange={(value) => patch({ title: value })}
              placeholder="e.g. Pick up a parcel at the West Gate station"
              maxLength={120}
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="task-category" className="text-sm font-medium text-slate-700">
              Category<span className="ml-0.5 text-rose-500">*</span>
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
              Urgency
            </label>
            <select
              id="task-urgency"
              className={SELECT_CLASS}
              value={form.urgency}
              onChange={(event) => patch({ urgency: event.target.value as Urgency })}
            >
              <option value="normal">Normal</option>
              <option value="urgent">Urgent</option>
            </select>
          </div>

          <Input
            label="Pickup address"
            required
            value={form.pickup}
            onValueChange={(value) => patch({ pickup: value })}
            placeholder="e.g. West Gate parcel locker"
            maxLength={120}
          />
          <Input
            label="Delivery address"
            required
            value={form.dropoff}
            onValueChange={(value) => patch({ dropoff: value })}
            placeholder="e.g. Meiyuan Building 6, Room 502"
            maxLength={120}
          />

          <Input
            label="Reward (CNY)"
            required
            type="number"
            value={form.reward}
            onValueChange={(value) => patch({ reward: value })}
            placeholder="5.00"
            min={1}
            max={500}
            step={0.01}
            hint="¥1.00 – ¥500.00, deducted from escrow on settlement"
          />

          <Input
            label="Deadline"
            required
            type="datetime-local"
            value={form.deadline}
            onValueChange={(value) => patch({ deadline: value })}
            hint="Expires automatically if no one is selected by then"
          />

          <Input
            label="Contact phone"
            value={form.contactPhone}
            onValueChange={(value) => patch({ contactPhone: value })}
            placeholder="Optional, visible to both parties"
            maxLength={20}
          />

          <div className="flex flex-col gap-1.5 sm:col-span-2">
            <label htmlFor="task-desc" className="text-sm font-medium text-slate-700">
              Notes
            </label>
            <textarea
              id="task-desc"
              value={form.description}
              onChange={(event) => patch({ description: event.target.value })}
              rows={3}
              maxLength={500}
              placeholder="Extra notes, e.g. pickup code or preferences"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm
                outline-none placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            />
          </div>
        </div>
      </section>

      {form.category === 'print' ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <div className="mb-1 flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">Print specs</h2>
            <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-700">
              Price is calculated by the server
            </span>
          </div>
          <p className="mb-4 text-xs text-slate-500">
            A4 B&W ¥0.20 / A4 color ¥0.80 / A3 B&W ¥0.40 / A3 color ¥1.60 per sheet,
            Double-sided is rounded up per copy.
          </p>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input
              label="Pages (per copy)"
              required
              type="number"
              value={form.pages}
              onValueChange={(value) => patch({ pages: value })}
              min={PRINT_LIMITS.pages.min}
              max={PRINT_LIMITS.pages.max}
              step={1}
            />
            <Input
              label="Copies"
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
                Color
              </label>
              <select
                id="print-color"
                className={SELECT_CLASS}
                value={form.color}
                onChange={(event) => patch({ color: event.target.value as PrintColor })}
              >
                <option value="bw">B&W</option>
                <option value="color">Color</option>
              </select>
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor="print-paper" className="text-sm font-medium text-slate-700">
                Paper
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
              Double-sided ({Number.isFinite(sheetsPerCopy) ? sheetsPerCopy : '—'} sheets per copy)
            </label>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <span className="text-slate-500">
              Unit {formatMoney(PRICE_PER_SHEET_CENTS[form.paper][form.color])} / sheet
            </span>
            <span className="text-slate-500">{totalSheets} sheets</span>
            <span className="ml-auto font-semibold tabular-nums text-slate-900">
              Print cost {formatMoney(printPrice)}
            </span>
          </div>
        </section>
      ) : (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-1 text-sm font-semibold text-slate-900">Cost breakdown</h2>
          <p className="mb-4 text-xs text-slate-500">
            The budget covers goods the runner advances; it is settled afterwards and can be left empty.
          </p>

          <div className="flex flex-col gap-3">
            {form.items.map((row, index) => (
              <div key={row.key} className="grid grid-cols-12 items-end gap-2">
                <div className="col-span-6">
                  <Input
                    label={index === 0 ? 'Name' : undefined}
                    value={row.name}
                    onValueChange={(value) => updateItem(row.key, { name: value })}
                    placeholder="e.g. Iced americano ×1"
                    maxLength={60}
                  />
                </div>
                <div className="col-span-2">
                  <Input
                    label={index === 0 ? 'Qty' : undefined}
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
                    label={index === 0 ? 'Unit price (CNY)' : undefined}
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
                    aria-label="Remove this line"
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
                + Add line
              </Button>
            </div>

            <Input
              label="Budget (CNY)"
              type="number"
              value={form.estCost}
              onValueChange={(value) => patch({ estCost: value })}
              placeholder="0.00"
              min={0}
              max={2000}
              step={0.01}
              hint="Fill in if the runner needs to advance money; it is escrowed and settled on delivery"
            />
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-brand-200 bg-brand-50/60 p-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="text-xs font-medium text-brand-700">Frozen immediately on publish</div>
            <div className="mt-1 text-2xl font-semibold tabular-nums text-brand-700">
              {formatMoney(escrowCents)}
            </div>
            <div className="mt-1 text-xs text-brand-700/70">
              Reward {formatMoney(Number.isFinite(rewardCents) ? rewardCents : Number.NaN)}
              {' + '}
              {form.category === 'print' ? 'Print cost' : 'Budget'}{' '}
              {formatMoney(Number.isFinite(costCents) ? costCents : Number.NaN)}
              {' = escrow'}
            </div>
          </div>

          <Button type="submit" loading={submitting} disabled={submitting}>
            Publish and escrow
          </Button>
        </div>

        <p className="mt-3 text-xs text-brand-700/70">
          Cancelling refunds in full; on receipt the platform takes 10% of the settled price as commission.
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
