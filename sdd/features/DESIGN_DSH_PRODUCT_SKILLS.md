# DSH product Skills

The original §§4 and 17 require six named product Skills. The working
Bundle exposes relevant tools and prompt guidance. It has no packaged
Skills catalog. This increment adds the six instruction entry points and
tests their availability through the installed Harness under AT-027.
[Define](DEFINE_BYBIT_AI_QUANT.md)

## Integration

The installed DSH CLI reports `0.2.2-rc.5`. The official `dsh-v0.2.2-rc.5`
tag resolves to `9c2670d3bce5275e0d1610272958121af87787bb`. At this version
`ctx.skills.registerProvider` owns an effect-scoped registration. The
bundled precedence rank is 600 and the `skill` consumer exposes the
selected definition through model and user invocation controls.
[Versioned registry](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/skills.md) · [Bundled provider example](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/experimental/skill-badge/src/index.ts)

Use one package-owned provider with six `skills/<name>/SKILL.md` files.
Each file defines its own catalog description and body. Parse only the
manifest's fixed paths when the `skills` service becomes available. The
catalog returns summaries. The full body is available through the DSH
loader on request. The registry owns invalidation and teardown. Missing or
invalid assets fail activation of the provider in a profile with the
service, so a partial package cannot appear complete. Profiles without the
service keep their existing Host tools.

The Skills refer to present tools and distinguish observed market data,
synthetic paper, provisional backtests, research evidence and venue receipts.
The Skills contain guidance only. Financial authority remains with the
native admission and approval paths. The bundled rank respects higher
priority definitions selected by Harness. The package adds no dependency.

## File manifest and verification

| Files | Change |
| --- | --- |
| `apps/dsh-plugin/skills/*/SKILL.md` | Six named task guides compatible with the actual Tool registry |
| `src/lib/product-skills.ts`, `src/index.ts`, `src/host-runtime.ts`, `package.json` | Fixed asset loader, one official bundled provider, optional service injection and archive inclusion |
| `scripts/check-bundle.ts`, official Plugin Manager smoke and fixture | Verify all six packed bodies, catalog summaries, official `skill` load, absence before install and after unload, upgrade and restore |
| README translations and build report | Document actual availability and limits |

Run the Skill metadata validator, workspace build and tests, packed archive
check and official Plugin Manager smoke with the disposable SDK profile.
Compare installed definitions to packed sources. Verify that upgrade replaces
the provider without leaving shadow copies and that removal invalidates its
catalog. Leave live-model follow-through and remaining §17 tools as separate
acceptance work.
