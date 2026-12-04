/**
 * 文印计价器。
 *
 * ★ 这张单价表必须与后端 `backend/errand/services/rules.py` 的
 *   `_PRICE_PER_SHEET_CENTS` 逐值一致，否则会出现「页面显示 3 元、冻结 3.5 元」，
 *   演示时会被当场对数。后端算法（同文件 `estimate_print_price`）：
 *
 *       sheets_per_copy = (pages + 1) // 2   if duplex else pages
 *       price           = sheets_per_copy * copies * 单价[paper][color]
 *
 * 单位：分。
 */
import type { PrintColor, PrintPaper } from '../types';

export const PRICE_PER_SHEET_CENTS: Record<PrintPaper, Record<PrintColor, number>> = {
  A4: { bw: 20, color: 80 },
  A3: { bw: 40, color: 160 },
};

/** 后端对这几档都有硬校验，前端提前拦，别把 400 留到提交时。 */
export const PRINT_LIMITS = {
  pages: { min: 1, max: 1000 },
  copies: { min: 1, max: 50 },
  /** 单行明细的 unit_price_cents 上限 */
  lineUnitMaxCents: 100000,
  /** 整单 est_cost_cents 上限 */
  estCostMaxCents: 200000,
} as const;

/**
 * @param duplex 双面为 true —— 页数按每份向上取整
 * @returns 总价（分）；参数非法时返回 NaN，由调用方提示
 */
export function estimatePrintPrice(
  pages: number,
  copies: number,
  color: PrintColor,
  duplex: boolean,
  paper: PrintPaper,
): number {
  if (!Number.isInteger(pages) || pages < PRINT_LIMITS.pages.min || pages > PRINT_LIMITS.pages.max) {
    return Number.NaN;
  }
  if (!Number.isInteger(copies) || copies < PRINT_LIMITS.copies.min || copies > PRINT_LIMITS.copies.max) {
    return Number.NaN;
  }

  const unit: number | undefined = PRICE_PER_SHEET_CENTS[paper]?.[color];
  if (unit === undefined) return Number.NaN;

  const sheetsPerCopy = duplex ? Math.ceil(pages / 2) : pages;
  return sheetsPerCopy * copies * unit;
}

/**
 * 文印单的明细行，与后端 `create_task` 生成的这一行完全一致。
 * 注意 unit_price_cents 是「每份」价，后端用 price // copies。
 *
 * 实际提交时**可以不传 items** —— 后端会用这一行覆盖它。这里保留函数是为了
 * 详情页展示与自测对数用。
 */
export function printLine(
  pages: number,
  copies: number,
  color: PrintColor,
  duplex: boolean,
  paper: PrintPaper,
  note?: string,
) {
  const price = estimatePrintPrice(pages, copies, color, duplex, paper);
  return {
    item_name: `${paper} print`,
    quantity: copies,
    unit_price_cents: Math.floor(price / copies),
    ...(note ? { note } : {}),
  };
}
