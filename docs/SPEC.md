# AI Deprecation Radar — Especificación Técnica y Funcional (SDD v1.0)

## 1. Propósito y Principios
**AI Deprecation Radar** es un índice diario automatizado, abierto y a coste **0 €** para monitorizar fechas de retirada (*deprecation / shutdown*), sustituciones recomendadas y diferencias de ciclo de vida entre nubes (Direct API, AWS Bedrock, Azure OpenAI, Vertex AI, OpenRouter) de modelos de IA.

Invariantes de diseño:
1. **Coste cero y sin secretos:** Python 3.10+ exclusivamente con biblioteca estándar (`src/`), frontend estático sin bundler (`docs/`), GitHub Actions en `ubuntu-latest` y GitHub Pages.
2. **Trazabilidad total:** cada registro incluye sus fuentes (`LiteLLM`, `OpenRouter`, `models.dev`, `Curated Official`) y enlace a la documentación oficial del proveedor.
3. **Privacidad:** `docs/HANDOFF.md` permanece solo en local (excluido en `.gitignore`) y todos los commits usan el correo `noreply` de GitHub.

## 2. Fuentes de Datos (Sin API Keys)
1. **LiteLLM Cost & Lifecycle Map:** `https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json` (`deprecation_date`, `litellm_provider`, `mode`, `max_tokens`).
2. **OpenRouter Models API:** `https://openrouter.ai/api/v1/models` (`expiration_date` / `expirationDate`, estado activo).
3. **`models.dev` API:** `https://models.dev/api.json` (metadatos de familia, fechas de lanzamiento y capacidades).
4. **Capa curada (`src/curated_migrations.json`):** reglas de modelo sustituto (`replacement_model`), notas de migración `EN | ES`, URLs oficiales de deprecations y registros oficiales complementarios.

## 3. Esquema Normalizado (`latest.json` y `deprecations.csv`)
Cada modelo rastreado en `models[]` contiene:
- `uid` (`platform_slug::id`), `id`, `name`, `canonical_family`
- `provider`, `provider_slug`, `platform`, `platform_slug`, `surface` (`"api"` | `"product"`), `is_api`
- `deprecation_date`, `shutdown_date`, `days_remaining`
- `urgency`:
  - `retired`: `days_remaining < 0`
  - `critical`: `0 <= days_remaining <= 30`
  - `soon`: `31 <= days_remaining <= 90`
  - `planned`: `days_remaining > 90`
- `status`: `"retired"` si `days_remaining < 0`, si no `"deprecated"`
- `replacement_model`, `migration_note_en`, `migration_note_es`
- `official_docs_url`, `pricing_radar_url`, `sources[]`
- `multi_cloud`: booleano (si `canonical_family` aparece en `>= 2` plataformas API)

Además, `latest.json` incluye:
- `summary`: `updated_at`, `date`, `total_tracked`, `upcoming_count`, `retired_count`, `urgency_counts`, `provider_count`, `platform_count`, `platform_counts`, `product_notices_count`, `product_platform_counts`, `multi_cloud_families_count`, `next_shutdown`, `next_direct_api_shutdown`, `sources_status`.
- `product_notices[]`: avisos de aplicaciones/productos no-API (`chatgpt/*` → `ChatGPT App`, `github_copilot/*` → `GitHub Copilot`) separados del ranking API, excluidos de `summary`, KPIs, `multi_cloud_groups`, `next_shutdown` y `feed.xml`.
- `multi_cloud_groups[]`: familias con fechas en varias nubes (`canonical_family`, `provider`, `min_days_remaining`, `max_days_remaining`, `spread_days`, `platforms[]`).

## 4. Artefactos Abiertos (`data/` y `docs/data/`)
- `latest.json`, `deprecations.csv`, `changelog.json` (máx. 90 días con fusión idempotente en el mismo día), `history.json` (máx. 365 días), `feed.xml` (RSS 2.0 válido) y `docs/data/bootstrap.js` (para ejecución offline `file://`).

## 5. Frontend (`docs/`, sin bundler)
- **Paleta MP206** Dark & Light, bilingüe **EN | ES**, `#app-version` (`v1.0.0`) en cabecera.
- **Semáforo de urgencia** interactivo (KPIs clicables que filtran la tabla).
- **Verificador de stack (`docs/checker.js`):** análisis 100% local en navegador de listas/JSON/`.env`/YAML/código pegado, informe Markdown, exportación `.ics` y URL compartible (`?stack=...`).
- **Comparativa multi-nube**, **Changelog**, **Gráficos SVG (`docs/charts.js`)**, **Exportación `.ics`** (individual o próximos 90 días), modal de detalle y guía, accesibilidad por teclado (`tabindex="0"`, restauración de foco).

## 6. Puerta de Calidad
- `python3 -m py_compile src/*.py tests/*.py`
- `python3 -m unittest discover -s tests -v`
- `node --check docs/i18n.js && node --check docs/charts.js && node --check docs/checker.js && node --check docs/app.js && node --check docs/data/bootstrap.js`
- `diff -q` entre `data/` y `docs/data/`
