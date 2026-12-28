# Protocol

How a website gives work to Lendpaw. The PC always starts the connection: it asks for a job, waits, does it, and sends the result.

Route and field names are in Spanish. They come from the first website that used the app, and renaming them would break it.

## Basics

- Every route starts with `https://YOUR-SITE/api/pc`.
- Every request carries `Authorization: Bearer KEY`. Compare it in constant time and answer `401` when it is wrong.
- `410` on any job route means *this job is no longer needed*: the PC drops it.
- Allow the `Lendpaw/X.Y.Z` user agent if your site has bot protection. After a `401` or `403` the app waits a minute before trying again.

## Routes for every module

| Route | Meaning |
|---|---|
| `GET /pedir` | "Any work?" Hold the request for up to 15 seconds. Answer `200` with a job, or `204` if there is none. The module's `params()` arrive in the query |
| `POST /chau` | "Goodbye": the PC was paused or closed. Stop counting on it |
| `POST /avance/{id}` | The job is still alive, sent every few seconds |
| `POST /resultado/{id}` | The result |
| `POST /error/{id}` | The job failed |

A job is a JSON object with at least an `id`, made only of characters that are safe in a URL. The PC counts as on while `/pedir` or `/avance` arrived in the last 25 seconds or so. If a job goes silent, give it to someone else or put it back in the queue.

## Module `upscale`

| Route | Details |
|---|---|
| `GET /pedir?placa=…&modelos=rapido,calidad` | `placa`: graphics card name. `modelos`: models this PC has |
| Job | `{"id", "modelo": "rapido" or "calidad", "escala": 2 or 4, "salida": ".jpg" or ".png"}` |
| `GET /foto/{id}` | The image to enlarge, as raw bytes |
| `POST /avance/{id}?p=0.35` | Progress from 0 to 1 |
| `POST /resultado/{id}?desde=0&total=123` | Raw bytes, in parts of up to 20 MB. `desde`: where this part starts. `total`: full size |
| `POST /error/{id}?texto=…` | What went wrong |

`rapido` is fast, `calidad` is slower and better.

## Module `mercadolibre`

| Route | Details |
|---|---|
| Job | `{"id", "consulta": "cube mirror/espejo -case", "paginas": 3, "baratos": false, "sitio": "com.ar"}` |
| `POST /avance/{id}` | `{"texto": "Reading page 2"}` |
| `POST /resultado/{id}` | `{"aviso": "", "items": [{"titulo", "precio", "moneda", "link", "envioGratis", "ok"}]}` |
| `POST /devolver/{id}` | The PC was paused halfway: put the job back in the queue |
| `POST /error/{id}` | `{"texto": "What went wrong"}` |

- `consulta`: every word is required, `a/b` accepts either, `-x` excludes.
- `paginas`: result pages to read, 1 to 20, for each combination of variants (6 combinations at most).
- `baratos`: ask Mercado Libre for the cheapest first.
- `sitio` (optional, `com.ar` by default): `com.ar`, `com.mx`, `com.br`, `cl`, `com.co`, `com.uy`, `com.pe`, `com.ec`, `com.ve`, `com.bo` or `com.py`.
- `items` has everything that was read. `ok` is true when the title matches. `precio` can be null.
- `aviso` explains why the search ended early, if it did.

Titles and links come from an outside page: escape the titles and check the links before showing them.
