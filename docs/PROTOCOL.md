# Protocol

How a website gives work to Lendpaw. The PC always starts the connection: it asks for a job, waits, does it, and sends the result.

Route and field names are in Spanish. They come from the first website that used the app, and renaming them would break it.

## Basics

- Every route starts with `https://YOUR-SITE/api/pc`.
- Every request carries `Authorization: Bearer KEY`. Compare it in constant time and answer `401` when it is wrong.
- `410` on any job route means *this job is no longer needed*: the PC drops it.
- Allow the `Lendpaw/X.Y.Z` user agent if your site has bot protection. After a `401` or `403` the app waits a minute before trying again.

## Routes

| Route | Meaning |
|---|---|
| `GET /pedir` | "Any work?" Hold the request for up to 15 seconds. Answer `200` with a job, or `204` if there is none. The extension's `params()` arrive in the query |
| `POST /chau` | "Goodbye": the PC was paused or closed. Stop counting on it |
| `POST /avance/{id}` | The job is still alive, sent every few seconds |
| `POST /resultado/{id}` | The result |
| `POST /error/{id}` | The job failed |

A job is a JSON object with at least an `id`, made only of characters that are safe in a URL. The PC counts as on while `/pedir` or `/avance` arrived in the last 25 seconds or so. If a job goes silent, give it to someone else or put it back in the queue.

`{id}` routes carry whatever body your extension sends: it decides what goes in `avance` and `resultado`. By default `error` is `{"texto": "What went wrong"}`. An extension can also use routes of its own under `/api/pc`.

## Delivering the extension

Optional: only for extensions with `"updates": "website"`. They use the same key as the other routes.

| Route | Meaning |
|---|---|
| `GET /extension` | `{"version": "1.1.0", "sha256": "…"}` of the newest `.paw`, or `404` if there is none |
| `GET /extension/archivo` | That `.paw`, as raw bytes, without `connection.json` |

This lets the website put new code on the PC, so protect the server and the key accordingly.

## Example

[examples/server.py](../examples/server.py) is a complete website in about 70 lines. Its other half is the extension in [examples/counter](../examples/counter).

Results come from outside your server: validate them, and escape any text before showing it on a page.
