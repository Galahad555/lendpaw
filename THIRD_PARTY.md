# Third-party components

The repository includes the Real-ESRGAN models. The release package also includes the rest.

| Component | License | Where |
|---|---|---|
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) models, converted to ncnn | BSD 3-Clause | `app/modules/upscale/models` (license text next to them) |
| [Python](https://www.python.org) 3.12, embeddable package | PSF License | `python/LICENSE.txt` |
| [ncnn](https://github.com/Tencent/ncnn) | BSD 3-Clause | `python/Lib/site-packages` |
| [NumPy](https://numpy.org) | BSD 3-Clause | `python/Lib/site-packages` |
| [Pillow](https://python-pillow.org) | MIT-CMU | `python/Lib/site-packages` |
| [pystray](https://github.com/moses-palmer/pystray) | LGPL 3.0 | `python/Lib/site-packages`, unmodified source, can be replaced |
| [certifi](https://github.com/certifi/python-certifi) | MPL 2.0 | `python/Lib/site-packages` |
| [six](https://github.com/benjaminp/six) | MIT | `python/Lib/site-packages` |
| [Microsoft Edge WebView2 SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2) | BSD-style, Microsoft | `app/modules/mercadolibre/reader` |

Each Python package keeps its full license text in its `*.dist-info` folder.
