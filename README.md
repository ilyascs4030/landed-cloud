# Landed · Cloud edition

**Search → Compare → Landed cost → Profit → Supplier**

[Deploy on Streamlit Community Cloud](DEPLOY.md) · [Checks and limits](VERIFICATION.md)

This repository is the web edition. Keep the separate Windows launcher and desktop environment off GitHub. There is no installation batch file, shared SQLite vault, customer account, paid LLM or background order submission.

## Start locally

In this folder with Python 3.12, create and activate an empty virtual environment. On Linux run

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Choose Sample to try fictional offers. For real offers, select Online. Search once per product and check the count per source. Source outages never silently substitute sample prices. SupplyClub lists packs. Shopify searches US listings and needs a production profile before sharing publicly. Confirm export, unit, size, variant, price, stock, minimum quantity and shipping with the seller. Matching uses available identifiers and visual evidence. Suggested matches may differ. Unknown MOQ is provisionally one unless excluded using Known MOQ only. Use the supplied CSV template for permitted supplier offers in USD. Use consistent product IDs only for identical packs.

Choose a destination and confirm current FX, freight, tariffs, tax treatment and selling fees. These are estimates using buyer inputs. The public FX feed may be cached for one hour. The app accepts a manual rate if the feed is unavailable. Check supplier evidence yourself. The editable RFQ uses product details, quantity and destination with a free template. Nothing is sent.

## Privacy and capacity

- Each browser session has separate Streamlit state. Searches, links, quotes, photos, uploaded offers and calculations are never put in a shared app database or model cache. Download files go to your own browser. Only public FX data, generic label vectors and the read-only inference model are reused. The server processes uploaded files. Avoid sensitive documents on public demos. The hosting platform and providers have their own logging policies.
- Selected providers receive query words or generated product terms. The app requests public product thumbnails from allowed hosts. The photo itself stays on the Streamlit server during processing. The model host receives a request for public weights only.
- **Compare → Search options → Save search** saves the words, quantity and MOQ cap. Open **Settings → Saved** to load, remove or download searches. Import your JSON in a later session. The backup excludes supplier files, image data, source switches, links and prices. Check filters after restoring. Refreshing or closing a tab can lose session data. Clear session before leaving a shared computer.
- Only the 89,117,001-byte quantized CLIP image encoder is fetched on first photo use. Its SHA-256 is checked before loading. The server may discard weights on restart. Photo types use precomputed CLIP text vectors in labels.npz. The cloud build omits general text embeddings, desktop CJ credentials, Adafruit integration and Qwen. Online text goes directly to providers. CSV text search uses keywords. Set LANDED_PHOTO to "0" to disable image inference. A blocked download or inference error prompts removal of the photo. Unsupported products can return no match. A process forcibly terminated by a host memory limit cannot show a fallback message.
- Use JPG, PNG or WebP up to 8 megapixels and 8 MB each. Catalogue CSV limit is 2 MB. Limit supplier photos to 20 and 20 MB combined. Online photo ranking considers at most 20 eligible distinct thumbnails. Model scores are similarities, not probabilities. No bulk price crawling.

## Files and testing

- app.py and design.py render the workflow. engine.py computes estimates and drafts the RFQ.
- market.py calls catalogue and currency services. sources.py validates sample and uploaded offers. vault.py manages session state and browser exports.
- get_models.py verifies the [Xenova CLIP model](https://huggingface.co/Xenova/clip-vit-base-patch32). intelligence.py handles images and search terms. visual.py filters and ranks products. labels.npz contains fixed label embeddings made from the v3.1 prompt list with its paired quantized text encoder.
- docs/agent-profile.json is a discovery template for Shopify. See DEPLOY.md for hosting. See [Shopify](https://shopify.dev/docs/agents/catalog/global-catalog), [SupplyClub](https://mysupplyclub.com/developers) and [ExchangeRate-API](https://www.exchangerate-api.com) for current access conditions.
- Run `python test_landed.py` for sample tests and `python test_cloud.py` for isolation and fallback tests. Add `--ai` to the first for model tests. Add `--live --photo` to the second for network checks. Inventory changes can alter live results.
- Optional browser test in a separate QA environment with Playwright and Chromium installed. Run Streamlit on port 8502, then run `python browser_test.py` from the repository root. Browser testing dependencies are excluded from cloud requirements.
