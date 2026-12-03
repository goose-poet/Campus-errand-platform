/**
 * 样式管线验收：在没有打包器的情况下，单独跑一遍 PostCSS + Tailwind。
 *
 *   node harness/css.cjs
 *
 * 能验到的：tailwind.config.js 语法正确、content 能扫到 .tsx、preflight 注入、
 * 自定义色板/阴影真的生成、index.css 里的 @apply 能解析（不存在的类会抛错）。
 * 验不到的：最终 dist 体积、CSS 压缩 —— 那些要 vite build。
 */
const fs = require('node:fs');
const path = require('node:path');
const postcss = require('postcss');
const tailwind = require('tailwindcss');

const ROOT = path.join(__dirname, '..');
const results = [];
let failed = 0;

const check = (name, ok, extra = '') => {
  results.push({ name, ok });
  if (ok) console.log(`  ✓ ${name}`);
  else {
    failed += 1;
    console.log(`  ✗ ${name}${extra ? `  — ${extra}` : ''}`);
  }
};

async function main() {
  console.log('\n1. Tailwind / PostCSS');
  const entry = path.join(ROOT, 'src/index.css');
  const source = fs.readFileSync(entry, 'utf8');

  check('index.css 用了 @tailwind 三条指令',
    ['@tailwind base', '@tailwind components', '@tailwind utilities'].every((d) => source.includes(d)));

  let css = '';
  try {
    const result = await postcss([tailwind({ config: path.join(ROOT, 'tailwind.config.js') })])
      .process(source, { from: entry });
    css = result.css;
    check('PostCSS + Tailwind 编译无异常', true);
  } catch (error) {
    check('PostCSS + Tailwind 编译无异常', false, error.message);
  }

  check('产出了 CSS（> 10 KB）', css.length > 10_000, `${css.length} 字符`);
  check('注入了 preflight（reset）', css.includes('*, ::before, ::after'));
  check('自定义色板 brand-600 已生成', css.includes('.bg-brand-600'));
  check('自定义阴影 shadow-card 已生成', css.includes('.shadow-card'));
  check('扫到了组件里的工具类（.grid / .rounded-2xl）',
    css.includes('.grid') && css.includes('.rounded-2xl'));
  check('没有残留未解析的 @apply',
    !/@apply/.test(css), (css.match(/@apply[^;]*;/g) || []).slice(0, 2).join(' '));

  console.log(`\n${'='.repeat(56)}`);
  const passed = results.length - failed;
  console.log(`样式管线：${passed}/${results.length} 通过${failed ? `，${failed} 项失败` : ''}`);
  console.log('='.repeat(56));
  process.exit(failed ? 1 : 0);
}

main().catch((error) => {
  console.error('脚本异常：', error);
  process.exit(2);
});
