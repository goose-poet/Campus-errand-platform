/**
 * 任务 E 自动化验收脚本（本机无浏览器时的替代方案）。
 *
 *   node harness/run.cjs
 *
 * 做的事：
 *   1. 纯函数单测：formatMoney / toCents / estimatePrintPrice / formatLeft
 *   2. jsdom 起真 DOM，把 React 应用挂上去
 *   3. 打真实后端（127.0.0.1:8000）走完 登录 → 广场 → 发布普通单 → 发布文印单 → 退出
 *
 * 断言写成「相对余额」，因此可以反复跑，不需要每次重建数据库。
 *
 * 前置：`tsc -p tsconfig.build.json` 已产出 build/，后端已 seed_demo 且跑在 8000。
 */
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

// 根 package.json 是 "type": "module"，tsc 产出的 CommonJS 需要自己的标记
const BUILD_DIR = path.join(__dirname, '..', 'build');
if (!fs.existsSync(path.join(BUILD_DIR, 'App.js'))) {
  console.error('缺少 build/ 产物，先跑：npm run verify（或 tsc -p tsconfig.build.json）');
  process.exit(2);
}
fs.writeFileSync(path.join(BUILD_DIR, 'package.json'), '{"type":"commonjs"}\n');

const API = 'http://127.0.0.1:8000';
const results = [];
let failed = 0;

function check(name, ok, extra = '') {
  results.push({ name, ok, extra });
  if (ok) console.log(`  ✓ ${name}`);
  else {
    failed += 1;
    console.log(`  ✗ ${name}${extra ? `  — ${extra}` : ''}`);
  }
}

const section = (title) => console.log(`\n${title}`);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// ---------------------------------------------------------------- 1. 纯函数

section('1. 纯函数（format / printPrice）');
{
  const { formatMoney, toCents, formatLeft, isOpenAndLive } = require('../build/utils/format.js');
  const { estimatePrintPrice } = require('../build/utils/printPrice.js');

  check('formatMoney(0) === ¥0.00', formatMoney(0) === '¥0.00', formatMoney(0));
  check('formatMoney(150000) === ¥1,500.00', formatMoney(150000) === '¥1,500.00', formatMoney(150000));
  check('formatMoney(NaN) === —', formatMoney(Number.NaN) === '—');
  check('formatMoney(-1250) === -¥12.50', formatMoney(-1250) === '-¥12.50', formatMoney(-1250));

  check('toCents("1.15") === 115', toCents('1.15') === 115, String(toCents('1.15')));
  check('toCents("0.29") === 29', toCents('0.29') === 29, String(toCents('0.29')));
  check('toCents("") 是 NaN', Number.isNaN(toCents('')));
  check('toCents("5") === 500', toCents('5') === 500, String(toCents('5')));

  check('10页双面2份A4黑白 = 200分', estimatePrintPrice(10, 2, 'bw', true, 'A4') === 200,
    String(estimatePrintPrice(10, 2, 'bw', true, 'A4')));
  check('10页单面2份A3彩色 = 3200分', estimatePrintPrice(10, 2, 'color', false, 'A3') === 3200,
    String(estimatePrintPrice(10, 2, 'color', false, 'A3')));
  check('0页 返回 NaN', Number.isNaN(estimatePrintPrice(0, 1, 'bw', true, 'A4')));
  check('51份 返回 NaN', Number.isNaN(estimatePrintPrice(1, 51, 'bw', true, 'A4')));

  check('formatLeft(0) === 已结束', formatLeft(0) === '已结束', formatLeft(0));
  check('isOpenAndLive 对过期单为 false',
    isOpenAndLive({ status: 'open', minutes_left: -1 }) === false);

  global.__formatMoney = formatMoney;
}

// ---------------------------------------------------------------- 2. 起 DOM

const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
  url: 'http://127.0.0.1:5173/',
  pretendToBeVisual: true,
});
const { window } = dom;

// Node 24 把 navigator / location 定义成只读 getter，只能 defineProperty 覆盖。
Object.assign(global, {
  window,
  document: window.document,
  HTMLElement: window.HTMLElement,
  HTMLInputElement: window.HTMLInputElement,
  HTMLSelectElement: window.HTMLSelectElement,
  HTMLTextAreaElement: window.HTMLTextAreaElement,
  Node: window.Node,
  Event: window.Event,
  MouseEvent: window.MouseEvent,
  KeyboardEvent: window.KeyboardEvent,
  localStorage: window.localStorage,
  requestAnimationFrame: (cb) => setTimeout(cb, 16),
  cancelAnimationFrame: (id) => clearTimeout(id),
  IS_REACT_ACT_ENVIRONMENT: true,
});
for (const key of ['navigator', 'location', 'history']) {
  Object.defineProperty(global, key, {
    value: window[key],
    configurable: true,
    writable: true,
  });
}
window.scrollTo = () => {};

const nodeFetch = globalThis.fetch;
// api.ts 里是相对路径 /api/…，node 的 fetch 需要绝对地址
globalThis.fetch = (input, init) => {
  const url = typeof input === 'string' && input.startsWith('/') ? API + input : input;
  return nodeFetch(url, init);
};

const React = require('react');
const { createRoot } = require('react-dom/client');
const { act } = require('react-dom/test-utils');
const { BrowserRouter } = require('react-router-dom');

const App = require('../build/App.js').default;
const { AuthProvider } = require('../build/contexts/AuthContext.js');
const { ToastProvider } = require('../build/components/common/Toast.js');

const root = createRoot(document.getElementById('root'));
const text = () => document.body.textContent || '';
const money = (cents) => global.__formatMoney(cents);

async function settle(times = 3) {
  for (let i = 0; i < times; i += 1) {
    // eslint-disable-next-line no-await-in-loop
    await act(async () => { await sleep(40); });
  }
}

async function until(predicate, label, timeoutMs = 8000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (predicate()) return true;
    // eslint-disable-next-line no-await-in-loop
    await act(async () => { await sleep(40); });
  }
  console.log(`    （超时等待：${label}）`);
  return false;
}

function setValue(el, value) {
  if (!el) throw new Error('找不到目标输入框');
  const proto = el instanceof window.HTMLTextAreaElement
    ? window.HTMLTextAreaElement.prototype
    : el instanceof window.HTMLSelectElement
      ? window.HTMLSelectElement.prototype
      : window.HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  el.dispatchEvent(new window.Event(
    el instanceof window.HTMLSelectElement ? 'change' : 'input',
    { bubbles: true },
  ));
}

const byLabel = (prefix) => {
  const label = [...document.querySelectorAll('label')]
    .find((el) => (el.textContent || '').trim().startsWith(prefix));
  return label ? document.getElementById(label.htmlFor) : null;
};

const action = async (fn) => {
  await act(async () => {
    fn();
    await sleep(30);
  });
};

const clickText = async (selector, needle) => {
  const el = [...document.querySelectorAll(selector)]
    .find((node) => (node.textContent || '').includes(needle));
  if (!el) throw new Error(`找不到包含「${needle}」的 ${selector}`);
  await action(() => el.click());
};

const cardCount = () =>
  document.querySelectorAll('a[href^="/tasks/"]:not([href="/tasks/new"])').length;

const apiGet = async (path, token) => {
  const response = await nodeFetch(`${API}${path}`, {
    headers: token ? { Authorization: `Token ${token}` } : {},
  });
  return { status: response.status, body: await response.json().catch(() => null) };
};

async function main() {
  // ------------------------------------------------------------ 3. 首屏

  section('2. 首屏与路由守卫');
  await act(async () => {
    root.render(
      React.createElement(
        React.StrictMode,
        null,
        React.createElement(
          BrowserRouter,
          null,
          React.createElement(
            ToastProvider,
            null,
            React.createElement(AuthProvider, null, React.createElement(App, null)),
          ),
        ),
      ),
    );
  });
  await settle(4);

  check('未登录访问 / 被重定向到登录页', text().includes('演示账号'));
  check('登录页显示三个演示账号',
    ['student01', 'runner01', 'admin'].every((name) => text().includes(name)));
  check('登录页有登录/注册两个 Tab', text().includes('注册'));

  // ------------------------------------------------------------ 4. 登录

  section('3. 登录（演示账号一键填 + 真实后端）');
  await clickText('button', 'student01');
  await settle(2);

  const userInput = document.querySelectorAll('form input')[0];
  const passInput = document.querySelectorAll('form input')[1];
  check('点演示账号后用户名已填入', userInput && userInput.value === 'student01',
    userInput && userInput.value);
  check('点演示账号后密码已填入', passInput && passInput.value === '123456');

  await action(() => document.querySelector('form button[type="submit"]').click());
  check('登录成功并进入任务广场', await until(() => text().includes('任务广场'), '任务广场'));
  check('localStorage 里写入了 token',
    Boolean(window.localStorage.getItem('campus_errand.token')));

  const token = window.localStorage.getItem('campus_errand.token');
  const meBefore = await apiGet('/api/auth/me/', token);
  const startBalance = meBefore.body.balance_cents;
  console.log(`    （起始余额：${startBalance} 分 = ${money(startBalance)}）`);

  check('topbar 余额与 /auth/me 一致', text().includes(money(startBalance)),
    text().slice(0, 90));

  // ------------------------------------------------------------ 5. 广场

  section('4. 任务广场');
  check('广场渲染出任务卡片', await until(() => cardCount() > 0, '卡片'),
    `卡片数=${cardCount()}`);
  check('卡片含「悬赏」', text().includes('悬赏'));
  check('卡片含「人投标」', text().includes('人投标'));
  check('筛选栏有「全部分类」与四种排序',
    text().includes('全部分类') && text().includes('悬赏最高') && text().includes('性价比'));

  setValue(document.querySelector('input[type="search"]'), '绝对不存在的标题zzz');
  await clickText('button', '搜索');
  check('无结果时显示空态', await until(() => text().includes('没有符合条件的任务'), '空态'));

  await clickText('button', '清空');
  check('清空筛选后列表恢复', await until(() => cardCount() > 0, '列表恢复'));
  check('清空筛选没有把 token 弄丢',
    window.localStorage.getItem('campus_errand.token') === token);
  check('清空后又回到「最新发布」', text().includes('最新发布'));

  // 分类筛选（广场的 select 用 aria-label 定位，和建单页的 id 不是一回事）
  setValue(document.querySelector('select[aria-label="分类"]'), 'print');
  await settle(3);
  check('按「文印」分类筛选有结果', await until(() => cardCount() > 0, '文印分类'));
  await clickText('button', '清空');
  await until(() => cardCount() > 0, '恢复全部');

  // ------------------------------------------------------------ 6. 普通单

  section('5. 发布普通任务');
  await clickText('a', '发布任务');
  check('进入发布页并显示托管预览', await until(() => text().includes('发布后立即冻结'), '发布页'));

  setValue(byLabel('标题'), '自动化验收-取快递');
  setValue(byLabel('取货地点'), '西门菜鸟驿站');
  setValue(byLabel('送达地点'), '梅园 6 栋 502');
  setValue(byLabel('悬赏金额'), '5.00');
  await settle(2);

  const escrowPreview = (text().match(/发布后立即冻结[\s\S]{0,40}/) || [''])[0];
  check('托管预览 = ¥5.00', escrowPreview.includes('¥5.00'), escrowPreview);

  // 先验一次校验失败：把悬赏改成 0.5 再提交
  setValue(byLabel('悬赏金额'), '0.5');
  await settle(1);
  await clickText('button', '发布并冻结');
  check('悬赏 ¥0.50 被本地拦截', await until(() => text().includes('悬赏需在'), '校验错误'));
  check('校验失败时没有发出请求（余额未变）',
    (await apiGet('/api/auth/me/', token)).body.balance_cents === startBalance);

  setValue(byLabel('悬赏金额'), '5.00');
  await settle(1);
  await clickText('button', '发布并冻结');
  check('普通任务发布成功', await until(() => text().includes('订单已发布'), '发布成功'));

  const afterCash = startBalance - 500;
  check('成功卡片显示冻结后余额', text().includes(money(afterCash)),
    (text().match(/冻结后余额[^¥]*¥[\d,.]+/) || [''])[0]);
  check('顶栏余额同步刷新', await until(() => text().includes(money(afterCash)), '顶栏余额'));

  // ------------------------------------------------------------ 7. 文印单

  section('6. 发布文印任务（实时计价 + 与服务端对价）');
  await clickText('button', '再发一单');
  await until(() => text().includes('发布后立即冻结'), '回落表单');

  setValue(byLabel('标题'), '自动化验收-打印简历');
  setValue(byLabel('取货地点'), '图书馆打印店');
  setValue(byLabel('送达地点'), '梅园 6 栋 502');
  setValue(byLabel('悬赏金额'), '2.00');

  setValue(document.getElementById('task-category'), 'print');
  check('分类切 print 后出现文印规格', await until(() => text().includes('文印规格'), '文印规格'));
  check('文印规格说明含单价表', text().includes('¥0.20'));

  setValue(byLabel('页数'), '10');
  setValue(byLabel('份数'), '1');
  await settle(2);

  check('10 页双面 1 份 A4 黑白 = ¥1.00', text().includes('文印费 ¥1.00'),
    (text().match(/文印费\s*¥[\d.]+/) || [''])[0]);
  check('托管预览 = ¥2.00 + ¥1.00 = ¥3.00', text().includes('¥3.00'),
    (text().match(/发布后立即冻结[\s\S]{0,40}/) || [''])[0]);

  await clickText('button', '发布并冻结');
  check('文印单发布成功（前后端算价一致）',
    await until(() => text().includes('订单已发布'), '文印单成功'));

  const afterPrint = afterCash - 300;
  check('文印单后余额正确', text().includes(money(afterPrint)),
    (text().match(/冻结后余额[^¥]*¥[\d,.]+/) || [''])[0]);

  // ------------------------------------------------------------ 8. 对数

  section('7. 与服务端对数');
  const meAfter = await apiGet('/api/auth/me/', token);
  check('/auth/me 余额与前端显示一致',
    meAfter.body.balance_cents === afterPrint,
    `${meAfter.body.balance_cents} vs ${afterPrint}`);

  const mine = await apiGet('/api/tasks/mine/?role=requester&page_size=10', token);
  const titles = (mine.body.results || []).map((task) => task.title);
  check('我的订单里能看到两张新单',
    titles.includes('自动化验收-取快递') && titles.includes('自动化验收-打印简历'),
    titles.slice(0, 3).join(','));

  const printTask = (mine.body.results || []).find((t) => t.title === '自动化验收-打印简历');
  check('服务端文印单 est_cost = 100 分', printTask && printTask.est_cost_cents === 100,
    printTask && String(printTask.est_cost_cents));
  check('服务端文印单 est_cost 与前端预览的 ¥1.00 一致',
    printTask && money(printTask.est_cost_cents) === '¥1.00');

  const board = await apiGet('/api/tasks/?page_size=5&sort=reward', token);
  check('广场接口 sort=reward 可用', board.status === 200 && board.body.results.length > 0);
  const rewards = board.body.results.map((task) => task.reward_cents);
  check('sort=reward 确实按悬赏降序',
    rewards.every((value, index) => index === 0 || rewards[index - 1] >= value),
    rewards.join(','));

  // ------------------------------------------------------------ 9. 错误路径

  section('8. 错误路径');
  const bad = await nodeFetch(`${API}/api/auth/login/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'student01', password: 'wrong' }),
  });
  const badBody = await bad.json();
  check('错密码返回 400 + VALIDATION_ERROR',
    bad.status === 400 && badBody.code === 'VALIDATION_ERROR', `${bad.status} ${badBody.code}`);

  check('未带 token 访问 /api/tasks/ 返回 401',
    (await apiGet('/api/tasks/')).status === 401);

  // ------------------------------------------------------------ 9. 退出

  section('9. 退出登录');
  await clickText('button', '退出');
  check('退出后回到登录页', await until(() => text().includes('演示账号'), '回登录页'));
  check('退出后 token 已清除', !window.localStorage.getItem('campus_errand.token'));

  // ------------------------------------------------------------ 10. 封装点名

  section('10. api.ts 十个封装逐个点名');
  const api = require('../build/services/api.js');
  const uniq = `e2e${Date.now().toString(36)}`;
  const deadline = new Date(Date.now() + 3600 * 1000).toISOString().slice(0, 19);

  const fresh = await api.login('student01', '123456');
  api.setToken(fresh.token);
  const balanceBefore = fresh.user.balance_cents;

  let registered = null;
  try {
    registered = await api.register({
      username: uniq,
      email: `${uniq}@my.cityu.edu.hk`,
      password: 'E2ePass!2026',
    });
    check('F01 register 返回 user + token',
      registered.user.username === uniq && typeof registered.token === 'string');
    check('F01 新用户初始余额为 0', registered.user.balance_cents === 0,
      String(registered.user.balance_cents));
  } catch (error) {
    check('F01 register 返回 user + token', false, error.message);
  }

  try {
    await api.register({ username: `${uniq}b`, email: 'x@example.com', password: 'E2ePass!2026' });
    check('F01 非校园邮箱被服务端拒绝', false, '居然成功了');
  } catch (error) {
    check('F01 非校园邮箱返回 VALIDATION_ERROR + fields.email',
      error instanceof api.ApiError && error.code === 'VALIDATION_ERROR'
        && typeof error.fields?.email === 'string',
      `${error.code} ${JSON.stringify(error.fields)}`);
  }

  api.setToken(registered.token);
  const newUser = await api.me();
  check('F04 me() 返回刚注册的用户', newUser.username === uniq);

  const bye = await api.logout();
  check('F03 logout 返回 detail', typeof bye.detail === 'string', JSON.stringify(bye));
  try {
    await api.me();
    check('退出后旧 token 失效（UNAUTHENTICATED）', false, '居然还能用');
  } catch (error) {
    check('退出后旧 token 失效（UNAUTHENTICATED）',
      error instanceof api.ApiError && error.code === 'UNAUTHENTICATED', error.code);
  }
  check('token 失效后本地 token 已被清掉',
    !window.localStorage.getItem('campus_errand.token'));

  // 建单/取消要用有钱的账号
  api.setToken((await api.login('student01', '123456')).token);

  let insufficient = false;
  try {
    await api.createTask({
      title: '自动化验收-余额不足', category: 'other',
      pickup_location: '一食堂', dropoff_location: '二食堂',
      reward_cents: 40000, est_cost_cents: 200000, deadline, urgency: 'normal',
    });
  } catch (error) {
    insufficient = error instanceof api.ApiError && error.code === 'INSUFFICIENT_BALANCE';
  }
  check('F09 托管额超过余额返回 INSUFFICIENT_BALANCE', insufficient);

  let tooCheap = false;
  try {
    await api.createTask({
      title: '自动化验收-悬赏太低', category: 'other',
      pickup_location: '一食堂', dropoff_location: '二食堂',
      reward_cents: 50, est_cost_cents: 0, deadline, urgency: 'normal',
    });
  } catch (error) {
    tooCheap = error instanceof api.ApiError && error.code === 'VALIDATION_ERROR';
  }
  check('F09 悬赏 ¥0.50 服务端也拒（VALIDATION_ERROR）', tooCheap);

  const created = await api.createTask({
    title: '自动化验收-封装取消', category: 'other',
    pickup_location: '一食堂', dropoff_location: '二食堂',
    reward_cents: 100, est_cost_cents: 0, deadline, urgency: 'normal',
    contact_phone: '13800000000',
  });
  check('F09 createTask 带 wallet_balance_cents = 原余额 - 100',
    created.wallet_balance_cents === balanceBefore - 100,
    `${created.wallet_balance_cents} vs ${balanceBefore - 100}`);

  const detail = await api.getTask(created.id);
  check('F10 getTask 返回详情与 next_statuses',
    detail.id === created.id && Array.isArray(detail.next_statuses));
  check('F10 详情里带了联系人电话（本人视角）', detail.contact_phone === '13800000000',
    String(detail.contact_phone));

  const cancelled = await api.cancelTask(created.id, '自动化验收，取消退款');
  check('F11 cancelTask 返回 refund_cents = 100', cancelled.refund_cents === 100,
    String(cancelled.refund_cents));

  try {
    await api.cancelTask(created.id, '再取消一次');
    check('F11 重复取消返回 INVALID_STATE', false, '居然成功了');
  } catch (error) {
    check('F11 重复取消返回 INVALID_STATE 409',
      error instanceof api.ApiError && error.code === 'INVALID_STATE', error.code);
  }

  const wallet = await api.getWallet();
  check('F23 取消后余额回到原值', wallet.balance_cents === balanceBefore,
    `${wallet.balance_cents} vs ${balanceBefore}`);

  const minePage = await api.myTasks({ role: 'requester', page_size: 3 });
  check('F12 myTasks 返回分页信封',
    Array.isArray(minePage.results) && typeof minePage.count === 'number',
    `${minePage.count} 条`);

  const boardPage = await api.listTasks({ page_size: 3, sort: 'latest' });
  check('F08 listTasks 的 page_size 生效',
    boardPage.results.length === 3 && boardPage.page_size === 3,
    `${boardPage.results.length}/${boardPage.page_size}`);

  const relogin = await api.login('student01', '123456');
  check('F02 login 换回 student01', relogin.user.username === 'student01');
  api.setToken(relogin.token);

  // ------------------------------------------------------------ 11. 登录回跳

  section('11. 登录后跳回原地址');
  api.setToken(null);
  window.history.pushState({}, '', '/tasks/new');
  window.dispatchEvent(new window.PopStateEvent('popstate'));
  await settle(3);
  check('未登录访问 /tasks/new 被送去 /login', window.location.pathname === '/login',
    window.location.pathname);

  await clickText('button', 'student01');
  await action(() => document.querySelector('form button[type="submit"]').click());
  const bounced = await until(() => window.location.pathname === '/tasks/new', '回跳 /tasks/new');
  check('登录后回到 /tasks/new（不是首页）', bounced, window.location.pathname);
  check('回跳后确实是发布页', text().includes('发布后立即冻结'));

  window.history.pushState({}, '', '/');
  window.dispatchEvent(new window.PopStateEvent('popstate'));
  await settle(2);

  console.log(`\n${'='.repeat(56)}`);
  const passed = results.length - failed;
  console.log(`结果：${passed}/${results.length} 通过${failed ? `，${failed} 项失败` : ''}`);
  console.log('='.repeat(56));

  await act(async () => { root.unmount(); });
  process.exit(failed ? 1 : 0);
}

main().catch((error) => {
  console.error('\n脚本异常：', error);
  process.exit(2);
});
