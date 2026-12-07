# Third-party notices

The [MIT license](../LICENSE) covers the original VerityOps AI application and
associated project documentation and original visual assets. The lockfiles
reference upstream software and this source snapshot does not ship installed
packages, compiled bundles, native binaries, or model weights.

Package names, versions and license declarations below come from the locked
Python distributions and the frontend lockfile and component inventory. When
redistributing a package or compiled distribution, consult its upstream terms
and preserve the applicable license and notice files. File-level MPL-2.0 applies
to covered files such as the certifi certificate bundle, applicable orjson
components, and lightningcss build components. Build tools and native bindings
are installed separately.

## External model and runtime

The reviewed Qwen2.5-3B-Instruct artifact runs in a separate local Ollama process.
The [publisher’s Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE)
governs the evaluated noncommercial model use. [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE)
is separately licensed. This repository provides no model or runtime binaries
and makes no commercial readiness claim.

## Visual and media attribution

The included hero, thumbnails, architecture diagrams, and synthetic product
captures are original VerityOps AI project assets attributed to Mithran A,
as recorded in the reviewed publication asset inventory. The captures show the
synthetic demo. The hosted Part 01 showcase is linked separately. Its soundtrack
and video are outside the source snapshot and MIT grant. Part 02 and the article
are pending.

## Python packages

| Package | Version | Declared license |
| --- | --- | --- |
| annotated-doc | 0.0.2 | MIT License |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.10.23 | MPL-2.0; Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.0 | BSD-3-Clause |
| distro | 1.9.0 | Apache License, Version 2.0; Apache Software License |
| fastapi | 0.165.2 | MIT |
| h11 | 0.16.0 | MIT; MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpcore2 | 2.18.0 | BSD-3-Clause |
| httpx | 0.28.1 | BSD License; BSD-3-Clause |
| httpx2 | 2.18.0 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| iniconfig | 2.3.1 | MIT |
| jsonpatch | 1.41 | BSD-3-Clause |
| jsonpointer | 3.8 | BSD License; Modified BSD License |
| langchain-core | 1.9.2 | MIT; MIT License |
| langchain-protocol | 0.0.22 | MIT; MIT License |
| langgraph | 1.2.25 | MIT |
| langgraph-checkpoint | 4.3.2 | MIT |
| langgraph-prebuilt | 1.1.3 | MIT |
| langgraph-sdk | 0.4.14 | MIT |
| langsmith | 0.16.9 | MIT |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| opentelemetry-sdk | 1.46.1 | Apache-2.0 |
| opentelemetry-semantic-conventions | 0.67b1 | Apache-2.0 |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) |
| ormsgpack | 1.13.0 | Apache-2.0 OR MIT |
| packaging | 25.0 | Apache Software License; BSD License |
| pluggy | 1.7.0 | MIT; MIT License |
| pydantic | 2.12.5 | MIT |
| pydantic_core | 2.41.5 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pytest | 9.2.0 | MIT |
| PyYAML | 6.0.3 | MIT; MIT License |
| requests | 2.34.2 | Apache Software License; Apache-2.0 |
| requests-toolbelt | 1.0.0 | Apache 2.0; Apache Software License |
| sniffio | 1.3.1 | Apache Software License; MIT License; MIT OR Apache-2.0 |
| starlette | 1.10.0 | BSD-3-Clause |
| tenacity | 9.2.1 | Apache-2.0 |
| truststore | 0.10.5 | MIT |
| typing-inspection | 0.4.4 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.0 | MIT |
| uuid_utils | 0.19.0 | BSD-3-Clause |
| uvicorn | 0.34.2 | BSD-3-Clause |
| websockets | 17.4 | BSD-3-Clause |
| xxhash | 4.0.2 | BSD-2-Clause |
| zstandard | 0.25.0 | BSD-3-Clause |

## Frontend packages

| Package | Version | Declared license | Scope |
| --- | --- | --- | --- |
| @adobe/css-tools | 4.5.0 | MIT | Development/optional |
| @asamuzakjp/css-color | 3.2.0 | MIT | Development/optional |
| @babel/code-frame | 7.29.7 | MIT | Development/optional |
| @babel/helper-validator-identifier | 7.29.7 | MIT | Development/optional |
| @babel/runtime | 7.29.10 | MIT | Development/optional |
| @csstools/color-helpers | 5.1.0 | MIT-0 | Development/optional |
| @csstools/css-calc | 2.1.4 | MIT | Development/optional |
| @csstools/css-color-parser | 3.1.0 | MIT | Development/optional |
| @csstools/css-parser-algorithms | 3.0.5 | MIT | Development/optional |
| @csstools/css-tokenizer | 3.0.4 | MIT | Development/optional |
| @jridgewell/resolve-uri | 3.1.2 | MIT | Development/optional |
| @jridgewell/sourcemap-codec | 1.6.0 | MIT | Development/optional |
| @jridgewell/trace-mapping | 0.3.31 | MIT | Development/optional |
| @oxc-project/types | 0.156.0 | MIT | Development/optional |
| @rolldown/binding-android-arm-eabi | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-android-arm64 | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-darwin-arm64 | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-darwin-x64 | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-freebsd-x64 | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-arm-gnueabihf | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-arm64-gnu | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-arm64-musl | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-ppc64-gnu | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-s390x-gnu | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-x64-gnu | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-linux-x64-musl | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-openharmony-arm64 | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-win32-arm64-msvc | 1.2.16 | MIT | Development/optional |
| @rolldown/binding-win32-x64-msvc | 1.2.16 | MIT | Development/optional |
| @rolldown/pluginutils | 1.0.1 | MIT | Development/optional |
| @testing-library/dom | 10.4.1 | MIT | Development/optional |
| @testing-library/jest-dom | 6.9.1 | MIT | Development/optional |
| dom-accessibility-api | 0.6.3 | MIT | Development/optional |
| @testing-library/react | 16.3.0 | MIT | Development/optional |
| @testing-library/user-event | 14.6.1 | MIT | Development/optional |
| @types/aria-query | 5.0.4 | MIT | Development/optional |
| @types/chai | 5.2.3 | MIT | Development/optional |
| @types/deep-eql | 4.0.2 | MIT | Development/optional |
| @types/estree | 1.0.10 | MIT | Development/optional |
| @types/node | 24.10.0 | MIT | Development/optional |
| @types/react | 19.3.0 | MIT | Development/optional |
| @types/react-dom | 19.3.0 | MIT | Development/optional |
| @vitejs/plugin-react | 6.2.1 | MIT | Development/optional |
| @vitest/mocker | 5.1.0 | MIT | Development/optional |
| @vitest/spy | 5.1.0 | MIT | Development/optional |
| agent-base | 7.1.4 | MIT | Development/optional |
| ansi-regex | 5.0.1 | MIT | Development/optional |
| ansi-styles | 5.2.0 | MIT | Development/optional |
| aria-query | 5.3.0 | Apache-2.0 | Development/optional |
| assertion-error | 2.0.1 | MIT | Development/optional |
| chai | 6.3.0 | MIT | Development/optional |
| css.escape | 1.5.1 | MIT | Development/optional |
| cssstyle | 4.6.0 | MIT | Development/optional |
| csstype | 3.2.3 | MIT | Development/optional |
| data-urls | 5.0.0 | MIT | Development/optional |
| debug | 4.4.3 | MIT | Development/optional |
| decimal.js | 10.6.0 | MIT | Development/optional |
| dequal | 2.0.3 | MIT | Development/optional |
| detect-libc | 2.1.2 | Apache-2.0 | Development/optional |
| dom-accessibility-api | 0.5.16 | MIT | Development/optional |
| entities | 6.0.1 | BSD-2-Clause | Development/optional |
| es-module-lexer | 2.3.2 | MIT | Development/optional |
| estree-walker | 3.0.3 | MIT | Development/optional |
| expect-type | 1.4.0 | Apache-2.0 | Development/optional |
| fdir | 6.5.0 | MIT | Development/optional |
| fsevents | 2.3.3 | MIT | Development/optional |
| html-encoding-sniffer | 4.0.0 | MIT | Development/optional |
| http-proxy-agent | 7.0.2 | MIT | Development/optional |
| https-proxy-agent | 7.0.6 | MIT | Development/optional |
| iconv-lite | 0.6.3 | MIT | Development/optional |
| indent-string | 4.0.0 | MIT | Development/optional |
| is-potential-custom-element-name | 1.0.1 | MIT | Development/optional |
| js-tokens | 4.0.0 | MIT | Development/optional |
| jsdom | 26.1.0 | MIT | Development/optional |
| lightningcss | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-android-arm64 | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-darwin-arm64 | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-darwin-x64 | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-freebsd-x64 | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-linux-arm-gnueabihf | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-linux-arm64-gnu | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-linux-arm64-musl | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-linux-x64-gnu | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-linux-x64-musl | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-win32-arm64-msvc | 1.33.0 | MPL-2.0 | Development/optional |
| lightningcss-win32-x64-msvc | 1.33.0 | MPL-2.0 | Development/optional |
| lru-cache | 10.4.3 | ISC | Development/optional |
| lz-string | 1.5.0 | MIT | Development/optional |
| magic-string | 1.4.5 | MIT | Development/optional |
| min-indent | 1.0.1 | MIT | Development/optional |
| ms | 2.1.3 | MIT | Development/optional |
| nanoid | 3.3.20 | MIT | Development/optional |
| nwsapi | 2.2.28 | MIT | Development/optional |
| obug | 3.0.0 | MIT | Development/optional |
| parse5 | 7.3.0 | MIT | Development/optional |
| picocolors | 1.1.1 | ISC | Development/optional |
| picomatch | 4.0.7 | MIT | Development/optional |
| postcss | 8.5.32 | MIT | Development/optional |
| prettier | 3.6.2 | MIT | Development/optional |
| pretty-format | 27.5.1 | MIT | Development/optional |
| punycode | 2.3.1 | MIT | Development/optional |
| react | 19.3.1 | MIT | Runtime |
| react-dom | 19.3.1 | MIT | Runtime |
| react-is | 17.0.2 | MIT | Development/optional |
| redent | 3.0.0 | MIT | Development/optional |
| rolldown | 1.2.16 | MIT | Development/optional |
| rrweb-cssom | 0.8.0 | MIT | Development/optional |
| safer-buffer | 2.1.2 | MIT | Development/optional |
| saxes | 6.0.0 | ISC | Development/optional |
| scheduler | 0.28.0 | MIT | Runtime |
| source-map-js | 1.2.2 | BSD-3-Clause | Development/optional |
| std-env | 4.3.0 | MIT | Development/optional |
| strip-indent | 3.0.0 | MIT | Development/optional |
| symbol-tree | 3.2.4 | MIT | Development/optional |
| tinybench | 6.2.3 | MIT | Development/optional |
| tinyexec | 1.3.1 | MIT | Development/optional |
| tinyglobby | 0.2.17 | MIT | Development/optional |
| tldts | 6.1.86 | MIT | Development/optional |
| tldts-core | 6.1.86 | MIT | Development/optional |
| tough-cookie | 5.1.2 | BSD-3-Clause | Development/optional |
| tr46 | 5.1.1 | MIT | Development/optional |
| typescript | 5.9.3 | Apache-2.0 | Development/optional |
| undici-types | 7.16.0 | MIT | Development/optional |
| vite | 8.3.5 | MIT | Development/optional |
| vitest | 5.1.0 | MIT | Development/optional |
| w3c-xmlserializer | 5.0.0 | MIT | Development/optional |
| webidl-conversions | 7.0.0 | BSD-2-Clause | Development/optional |
| whatwg-encoding | 3.1.1 | MIT | Development/optional |
| whatwg-mimetype | 4.0.0 | MIT | Development/optional |
| whatwg-url | 14.2.0 | MIT | Development/optional |
| why-is-node-running | 3.2.1 | MIT | Development/optional |
| ws | 8.23.1 | MIT | Development/optional |
| xml-name-validator | 5.0.0 | Apache-2.0 | Development/optional |
| xmlchars | 2.2.0 | MIT | Development/optional |
| zod | 4.6.7 | MIT | Runtime |
