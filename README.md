# What Can I Recycle

A Flask site that shows UK council recycling rules and bin collection days, and helps identify how to recycle an item.

- `/` postcode lookup, council summary, search
- `/area/<service>` bins, what goes in each, drop-off items, collection days
- `/whatisit` question tree (type of material, then plastic resin code or shape)
- `/item/<material>` answer for your council, or general UK guidance
- `/about` renders `data/about.md`. Edit that file with your own text.

The only cookie is `wcir_location` (postcode, service, address id). See `/privacy`.

## Run locally

```
uv sync
uv run flask --app recycling.app:create_app run --debug
uv run pytest
```

## Data

All content lives in `data/`. No database.

| File | Content |
|---|---|
| `materials.yaml` | Items, their category, plastic polymer, synonyms, general UK guidance |
| `questionnaire.yaml` | The `/whatisit` question tree. Leaves are material ids. |
| `services/<id>.yaml` | One waste service: GSS codes, streams, containers, per-material rules |
| `about.md` | Text for `/about` |

Check your edits before you deploy:

```
uv run python -m recycling.tools.validate     # schema, references, tree cycles, category checks
uv run python -m recycling.tools.coverage     # material x service table, '-' means general guidance
uv run python -m recycling.tools.probe bexley "DA6 8HH" "1 south"   # live call to one council
```

`probe` sends real requests. Use it sparingly.

## Add a council

1. Find its GSS code: `https://api.postcodes.io/postcodes/<postcode>`, field `codes.admin_district`.
2. Copy a file in `data/services/` and edit it. The file name must equal `id`.
3. Add rules for materials. Materials without a rule show general guidance.
4. Optional collection days: add `lookup.adapter` and `lookup.rounds`, then register the adapter in
   `src/recycling/adapters/registry.py`.
   - Council on the SocietyWorks "WasteWorks" platform (Bexley, Bromley, Sutton, Kingston): one line,
     `SocietyWorks("https://waste.example.gov.uk/")`.
   - Other councils: write a class with `find_addresses(postcode)` and `get_collections(address_id)`
     (see `adapters/greater_cambridge.py`). Raise `AdapterError` on failure.
   - Use `probe` to find the exact round names the council returns, and put them in `lookup.rounds`.
5. Without `lookup`, the site shows the rules and a link to the council's bin day page.

## How the site protects council servers

- All outbound calls go through `recycling/http.py`: 1 request per second per host, 5 second timeout.
- Caches (`recycling/cache.py`): postcode to council 30 days, address list 7 days, schedule 24 hours.
- A failed council call is remembered for 10 minutes. The page shows the rules and a link to the council.
- Cloud Run runs one instance with one worker process, so one cache serves every visitor.
  A cold start empties the cache.

## Deploy to Google Cloud Run

One-time setup:

1. Create a GCP project, attach billing, and set a budget alert.
2. `gcloud auth login`, then `gcloud config set project <id>`.
3. `gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com`
4. Run `./deploy.sh`. It validates the data, runs the tests, then runs `gcloud run deploy` with
   `--max-instances 1 --min-instances 0 --allow-unauthenticated` in `europe-west1`.

Custom domain: buy a domain, then `gcloud beta run domain-mappings create --service recycling --domain <domain> --region europe-west1`
and add the DNS records it prints. If domain mappings are not available in your region, put Firebase Hosting
in front with a rewrite to the service.

Routine update: edit YAML, run `validate`, commit, run `./deploy.sh`.
