export const CSS = `
.bq-viewport { flex: 1 1 auto; min-height: 0; min-width: 0; height: 100%; overflow-y: auto; scrollbar-gutter: stable; }
.bq-viewport:focus-visible { outline: 2px solid var(--dsw-alias-brand-primary, Highlight); outline-offset: -2px; }
.bq-viewport::-webkit-scrollbar { width: 10px; }
.bq-viewport::-webkit-scrollbar-thumb { background: var(--dsw-alias-label-tertiary, #808080);
  border: 2px solid transparent; background-clip: padding-box; border-radius: 10px; }
.bq-viewport::-webkit-scrollbar-thumb:hover { background-color: var(--dsw-alias-label-secondary, #666); }
.bq-root { box-sizing: border-box; padding: calc(var(--dsh-frame-top-clearance, 16px) + 12px) 28px 64px;
  width: 100%; min-width: 0; max-width: 1180px; margin: 0 auto; color: var(--dsw-alias-label-primary); font-size: 13px; line-height: 1.5; overflow-wrap: anywhere; }
.bq-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 4px; }
.bq-title { margin: 0; font-size: 18px; font-weight: 600; }
.bq-sub { color: var(--dsw-alias-label-tertiary); font-size: 12px; margin: 0 0 16px; }
.bq-market-source { margin: 8px 0; font-size: 12px; overflow-wrap: anywhere; }
.bq-badges { display: flex; gap: 6px; flex-wrap: wrap; margin-left: auto; align-items: center; }
.bq-badge { font-size: 11px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--dsw-alias-border-l2);
  color: var(--dsw-alias-label-secondary); white-space: nowrap; }
.bq-badge-good { color: var(--dsw-alias-state-success-primary); border-color: var(--dsw-alias-state-success-primary); }
.bq-badge-warn { color: var(--dsw-alias-state-warn-primary); border-color: var(--dsw-alias-state-warn-primary); }
.bq-button { font: inherit; font-size: 12px; color: var(--dsw-alias-label-primary); background: var(--dsw-alias-bg-layer-2);
  border: 1px solid var(--dsw-alias-border-l2); border-radius: 8px; padding: 5px 12px; cursor: pointer; }
.bq-button:hover { background: var(--dsw-alias-interactive-bg-hover); }
.bq-button:focus-visible { outline: 2px solid var(--dsw-alias-brand-primary); outline-offset: 1px; }
.bq-controls { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 14px; }
.bq-field { display: flex; align-items: center; flex-wrap: wrap; min-width: 0; gap: 6px; }
.bq-label { color: var(--dsw-alias-label-tertiary); font-size: 12px; }
.bq-input { font: inherit; color: var(--dsw-alias-label-primary); background: var(--dsw-alias-bg-layer-2);
  border: 1px solid var(--dsw-alias-border-l2); border-radius: 8px; padding: 5px 10px; width: 120px; }
.bq-tabs { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 2px; background: var(--dsw-alias-bg-layer-2); border-radius: 9px; }
.bq-tab { font: inherit; font-size: 12px; color: var(--dsw-alias-label-secondary); background: transparent; border: 0;
  border-radius: 7px; padding: 4px 10px; cursor: pointer; }
.bq-tab[aria-pressed="true"] { background: var(--dsw-alias-bg-layer-1); color: var(--dsw-alias-label-primary); box-shadow: 0 0 0 1px var(--dsw-alias-border-l2); }
.bq-card { background: var(--dsw-alias-bg-layer-1); border: 1px solid var(--dsw-alias-border-l1); border-radius: 12px; padding: 14px 16px; }
.bq-price-row { display: flex; align-items: flex-end; gap: 20px; flex-wrap: wrap; margin-bottom: 12px; }
.bq-price { font-size: 30px; font-weight: 600; letter-spacing: -0.5px; font-variant-numeric: tabular-nums; }
.bq-price-meta { display: flex; gap: 18px; flex-wrap: wrap; }
.bq-meta-item { display: flex; flex-direction: column; gap: 1px; }
.bq-meta-label { font-size: 11px; color: var(--dsw-alias-label-tertiary); }
.bq-meta-value { font-variant-numeric: tabular-nums; }
.bq-up { color: var(--dsw-alias-state-success-primary); }
.bq-down { color: var(--dsw-alias-state-error-primary); }
.bq-chart { display: block; width: 100%; height: auto; margin-top: 6px; }
.bq-grid-line { stroke: var(--dsw-alias-border-l1); stroke-width: 1; }
.bq-axis-text { fill: var(--dsw-alias-label-secondary); font-size: 11px; font-variant-numeric: tabular-nums; }
.bq-legend { display: flex; gap: 14px; flex-wrap: wrap; color: var(--dsw-alias-label-tertiary); font-size: 11px; margin-top: 6px; }
.bq-legend-dot { display: inline-block; width: 8px; height: 2px; border-radius: 1px; vertical-align: middle; margin-right: 5px; }
.bq-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); gap: 12px; margin-top: 12px; }
.bq-grid > .bq-card { min-width: 0; overflow-x: auto; }
.bq-card-title { margin: 0 0 10px; font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 8px; }
.bq-card-title span { color: var(--dsw-alias-label-tertiary); font-weight: 400; font-size: 11px; }
.bq-kv { display: grid; grid-template-columns: repeat(auto-fit, minmax(90px, 1fr)); gap: 10px; margin-bottom: 12px; }
.bq-kv-item { display: flex; flex-direction: column; gap: 1px; }
.bq-table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.bq-table th { text-align: left; font-weight: 500; font-size: 11px; color: var(--dsw-alias-label-tertiary); padding: 4px 6px; border-bottom: 1px solid var(--dsw-alias-border-l1); }
.bq-table td { padding: 5px 6px; border-bottom: 1px solid var(--dsw-alias-border-l1); }
.bq-table tr:last-child td { border-bottom: 0; }
.bq-num { text-align: right; }
.bq-empty { color: var(--dsw-alias-label-tertiary); font-size: 12px; padding: 6px 0; }
.bq-error { border: 1px solid var(--dsw-alias-state-error-primary); border-radius: 10px; padding: 10px 12px; margin-bottom: 12px; }
.bq-error-title { color: var(--dsw-alias-state-error-primary); font-weight: 600; margin-bottom: 2px; }
.bq-hint { color: var(--dsw-alias-label-tertiary); font-size: 11px; margin-top: 14px; }
.bq-ai-last { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--dsw-alias-border-l1); }
.bq-ai-thesis { color: var(--dsw-alias-label-secondary); font-size: 12px; margin-top: 4px; max-width: 80ch; }
.bq-spark { display: block; width: 100%; height: 40px; margin-top: 4px; }
.bq-readiness-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
.bq-readiness-grid div { display: flex; flex-direction: column; gap: 2px; }
.bq-account { margin-top: 12px; }
.bq-account-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.bq-account-values { margin: 14px 0; grid-template-columns: repeat(auto-fit, minmax(128px, 1fr)); }
.bq-account-table h3 { margin: 12px 0 4px; font-size: 12px; }
.bq-account-scroll { min-width: 0; max-width: 100%; overflow-x: auto; overscroll-behavior-x: contain; }
.bq-account-scroll:focus-visible { outline: 2px solid var(--dsw-alias-brand-primary); outline-offset: 2px; }
.bq-account-scroll .bq-table { overflow-wrap: normal; }
.bq-account-scroll td { white-space: nowrap; }
.bq-account-id { display: block; min-width: 12ch; max-width: 20ch; white-space: normal; overflow-wrap: anywhere; }
.bq-instruments { margin-top: 12px; }
.bq-instrument-title { font-size: 13px; font-weight: 600; cursor: pointer; }
.bq-instrument-filters, .bq-instrument-pages { display: flex; align-items: end; gap: 10px; flex-wrap: wrap; margin: 10px 0; }
.bq-instrument-pages { align-items: center; }
.bq-instrument-watchlist { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--dsw-alias-border-l1); }
.bq-instrument-tags { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; padding: 0; }
.bq-instrument-tags li { display: flex; align-items: center; gap: 6px; padding: 2px 6px; border: 1px solid var(--dsw-alias-border-l1); border-radius: 6px; }
.bq-research { margin-top: 12px; }
.bq-strategy-center { margin-top: 12px; }
.bq-risk { margin-top: 12px; }
.bq-strategy-center select { max-width: min(540px, 100%); }
.bq-strategy-center details { margin: 8px 0; }
.bq-research-form { display: flex; align-items: end; gap: 10px; flex-wrap: wrap; margin: 10px 0; }
.bq-research-identity { overflow-wrap: anywhere; }
.bq-repository-evidence { min-width: 0; margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--dsw-alias-border-l1); }
.bq-repository-evidence .bq-field { display: flex; flex-direction: column; align-items: stretch; margin-bottom: 8px; }
.bq-repository-evidence .bq-input { box-sizing: border-box; width: 100%; min-width: 0; }
.bq-repository-selectors { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(220px, 100%), 1fr)); gap: 10px; }
.bq-repository-proof { min-width: 0; margin: 8px 0; padding: 10px; border: 1px solid var(--dsw-alias-border-l1); border-radius: 8px; }
.bq-repository-proof summary { cursor: pointer; }
.bq-repository-fact { display: flex; flex-direction: column; gap: 2px; margin: 6px 0; min-width: 0; }
.bq-repository-evidence code, .bq-repository-evidence a { white-space: normal; overflow-wrap: anywhere; }
.bq-repository-excerpt { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 360px; overflow: auto; }
.bq-repository-choices { margin: 12px 0; }
.bq-repository-files { display: flex; flex-wrap: wrap; gap: 6px; }
.bq-repository-files button { max-width: 100%; overflow-wrap: anywhere; text-align: left; }
.bq-research-roles { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(235px, 100%), 1fr)); gap: 8px; list-style: none; padding: 0; }
.bq-research-roles li { padding: 10px; border: 1px solid var(--dsw-alias-border-l1); border-radius: 6px; overflow-wrap: anywhere; }
.bq-research-roles p { margin: 6px 0 0; }
.bq-system-details { margin-top: 16px; }
.bq-system-details > summary { color: var(--dsw-alias-label-tertiary); font-size: 12px; cursor: pointer; }
.bq-system-details[open] > summary { margin-bottom: 8px; }
@media (max-width: 720px) { .bq-root { padding: calc(var(--dsh-frame-top-clearance, 16px) + 8px) 14px 48px; } .bq-price { font-size: 24px; } }
`
