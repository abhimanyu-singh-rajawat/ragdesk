<h1 align="center">Ragdesk</h1>

<p align="center"><b>Chat with your own documents. Self-hosted, open source, works with any AI model.</b></p>

<p align="center">
  <a href="#getting-started-step-by-step">Get started</a> ·
  <a href="#using-kaggles-free-gpus">Free GPU setup</a> ·
  <a href="#run-with-docker">Docker</a> ·
  <a href="https://github.com/abhimanyu-singh-rajawat/ragdesk/discussions">Discussions</a>
</p>

<p align="center"><img src="docs/screenshot.png" alt="Ragdesk answering a question about research papers, with numbered citations and source chips" width="900"></p>

**A self-hosted, open-source RAG platform for your own documents.** Point it at any document collection (company policies, research papers, manuals, contracts, course material, support docs) and get a chat interface that answers *only* from those documents, with every claim linked to the exact file and page.

Everything is configurable: the language model, the embedding model, chunking, OCR languages, the app's name and the assistant's instructions. The code is small and plain Python/JS, so it's easy to fork and adapt.

- **Upload anything**: PDF, DOCX, PPTX/PPT, TXT/MD, images, or a `.zip` of whole folders. Scanned pages and photos are OCR'd automatically.
- **Collections**: group documents (e.g. *HR policies*, *Product manuals*) and search one or all of them.
- **Cited answers**: numbered citations open the source passage, so you can check every answer.
- **Image questions**: attach or paste a photo of a question; the text is read with OCR (or sent straight to a vision model).
- **Answer length**: short, medium or detailed.
- **Settings in the app**: switch AI provider and model, test the connection, give the assistant a role, tone or language, and tune creativity and retrieval, all without touching files.
- **Light and dark mode**, and it works on phones.
- **Bring any LLM**: anything with an OpenAI-compatible API: Ollama on your laptop, a free GPU on Kaggle, OpenAI, OpenRouter, Groq and more.
- **Private by default**: documents and the search index stay on your machine. Only the question and the retrieved passages are sent to the LLM you configure.

```
                  ┌────────────────────────────── your machine ──────────────────────────────┐
 upload ───────►  │ extract text ─► OCR scans/photos ─► chunk ─► embed (bge-m3) ─► index     │
                  │                                                                 │        │
 question ─────►  │ embed question ─► top-k passages ───────────────────────────────┘        │
 (text or image)  │        │                                                                 │
                  └────────┼─────────────────────────────────────────────────────────────────┘
                           ▼
              any OpenAI-compatible LLM  ─►  streamed answer with [1] [2] citations
        (Ollama · Kaggle vLLM · OpenAI · ...)
```

## Getting started (step by step)

No coding needed. Just follow these steps in order.

**Step 1: Install Python (one time only)**
- Download Python from [python.org/downloads](https://www.python.org/downloads/) (version 3.10 or newer).
- On Windows, tick the box **"Add Python to PATH"** on the first screen of the installer, then click *Install Now*.

**Step 2: Download Ragdesk**
- At the top of this page, click the green **Code** button, then **Download ZIP**.
- Unzip it somewhere easy to find, like your Desktop.

> **On Windows?** Just double-click **`start.bat`** in the folder. It installs everything on the first run and opens Ragdesk in your browser, so you can skip Steps 3–5 and 7. Then connect an AI model in **Settings** (Step 6).

**Step 3: Open a terminal inside the folder**
- **Windows:** open the unzipped `ragdesk` folder, click the address bar at the top, type `cmd` and press Enter.
- **Mac:** right-click the folder and choose **New Terminal at Folder**.

**Step 4: Install what Ragdesk needs (one time only)**

Copy this line, paste it into the black window and press Enter. It takes a few minutes.
```
pip install -r requirements.txt
```

**Step 5: Create your settings file**
- In the folder, find the file `.env.example`.
- Make a copy of it and rename the copy to exactly `.env`.
- You can leave it as it is. Everything important can be changed later in the app's **Settings** screen.

**Step 6: Connect an AI model.** Open Ragdesk, click **Settings** (bottom left), and pick one of these. There are one-click buttons for each:
- **Free, using Kaggle's computers (recommended if you're unsure):** follow [Using Kaggle's free GPUs](#using-kaggles-free-gpus) below. It gives you an address and key to paste into Settings.
- **Free, on your own computer:** install [Ollama](https://ollama.com), then run `ollama pull qwen3:8b` once. The default `.env` already points to it. This needs a fairly powerful computer.
- **Paid service (fastest, easiest):** for example OpenAI. Click **OpenAI**, paste your API key, and click **Save**.

Click **Test connection** to check it works. The dot next to the model name at the top turns green.

**Step 7: Start Ragdesk**

Type this in the black window and press Enter:
```
python run.py
```
The first start downloads a search model (about 2 GB), so give it a few minutes. When you see `Uvicorn running`, it's ready.

**Step 8: Use it**
- Open your web browser and go to **http://localhost:8000**.
- Drag your documents onto the left side panel, wait for them to finish processing, then ask questions!

To start Ragdesk again another day, double-click `start.bat` (Windows), or repeat **Step 3** and **Step 7**.

<details>
<summary><b>For developers</b></summary>

```bash
git clone https://github.com/abhimanyu-singh-rajawat/ragdesk.git && cd ragdesk
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then set the LLM_* values
python run.py                                          # http://localhost:8000
```
</details>

## Run with Docker

One command, no Python needed. Replace the three `LLM_` values with your model (see [Choosing an LLM](#choosing-an-llm)):

```bash
docker run -d --name ragdesk -p 8000:8000 -v ragdesk-data:/app/data \
  -e LLM_BASE_URL=https://api.openai.com/v1 -e LLM_API_KEY=sk-... -e LLM_MODEL=gpt-4o-mini \
  ghcr.io/abhimanyu-singh-rajawat/ragdesk:latest
```

Then open http://localhost:8000. Your documents and index are kept in the `ragdesk-data` volume.

- **Using Ollama on the same computer?** Set `LLM_BASE_URL=http://host.docker.internal:11434/v1`.
- Settings changed in the app last until the container is recreated. For permanent settings, pass them with `-e` or `--env-file .env`.
- To build the image yourself: `docker build -t ragdesk .`

## Choosing an LLM

Ragdesk talks to any `/v1/chat/completions` endpoint. Set these in `.env`:

| Option | `LLM_BASE_URL` | `LLM_MODEL` | Notes |
|---|---|---|---|
| **Ollama** (local, free) | `http://localhost:11434/v1` | `qwen3:8b`, `llama3.1:8b`, ... | Needs a decent GPU or Apple Silicon for good speed. |
| **Kaggle** (free GPUs) | URL printed by the notebook | `ragdesk-llm` | Runs Qwen3-32B on 2× T4. See [Using Kaggle's free GPUs](#using-kaggles-free-gpus). |
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4o-mini` | Set `LLM_API_KEY`. Supports `LLM_VISION=true`. |
| **OpenRouter / Groq / Together** | their base URL | any listed model | Set `LLM_API_KEY`. |

For Qwen3 models on Ollama or vLLM, add the line below to skip the slow "thinking" phase:

```
LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}
```

No GPU? See [Using Kaggle's free GPUs](#using-kaggles-free-gpus) to run a 32B model for free.

## Using Kaggle's free GPUs

**What is this?** AI models need a powerful graphics card (GPU) to run well. [Kaggle](https://www.kaggle.com) is a free website, owned by Google, that lends you powerful GPUs for about **30 hours every week**. You can use them to run the AI for Ragdesk at no cost, even on a basic laptop.

This repo has two ready-made Kaggle files ("notebooks") in the `notebooks` folder:
- **`kaggle_llm_server.ipynb`**: runs the AI that writes the answers. **Most people only need this one.**
- **`kaggle_ingest.ipynb`**: only needed if you have hundreds of documents. See [Part C](#part-c-optional-processing-lots-of-documents-on-kaggle).

### Part A: Set up your Kaggle account (one time only)

1. Go to [kaggle.com](https://www.kaggle.com) and click **Register**. Signing up with Google is easiest.
2. Click your profile picture (top right) and go to **Settings**.
3. Find **Phone Verification** and verify your phone number.
   This step is required. Without it, Kaggle won't let you use GPUs or the internet in notebooks.

### Part B: Start the free AI

1. **Download the notebook file.** In this repo, open the `notebooks` folder, click `kaggle_llm_server.ipynb`, then click the **download** button (↓ arrow, top right of the file).
2. **Open it on Kaggle.** On kaggle.com, click **+ Create** (top left), then **New Notebook**. In the new notebook, click **File**, then **Import Notebook**, and choose the file you just downloaded.
3. **Turn on the GPU and internet.** On the right side, open **Session options** (if you don't see it, click the small arrow on the right edge):
   - **Accelerator:** choose **GPU T4 x2**.
   - **Internet:** switch it **On**.
4. **Start it.** Click **Run All** at the top (the ▶▶ double-play button).
   - Don't use "Save Version"; that won't work for this.
5. **Wait about 10–20 minutes.** It's downloading and starting the AI. You'll see text scrolling by; that's normal.
6. **Copy the result.** When it's done, the bottom of the page shows lines like these:
   ```
   LLM_BASE_URL = https://some-random-words.trycloudflare.com/v1
   LLM_API_KEY  = srag-AbC123...
   LLM_MODEL    = ragdesk-llm
   ```
7. **Paste them into Ragdesk.** In Ragdesk, open **Settings**, click the **Kaggle** button, then paste the address into **API base URL** and the key into **API key**, and click **Save**.

   Or, if you prefer editing files: open `.env` in Notepad and replace the matching lines, **without spaces around `=`**:
   ```
   LLM_BASE_URL=https://some-random-words.trycloudflare.com/v1
   LLM_API_KEY=srag-AbC123...
   LLM_MODEL=ragdesk-llm
   LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}
   ```
   Save the file. In Ragdesk, the dot next to the model name at the top turns **green** when it's connected.

**Good to know**
- **Keep the Kaggle tab open** while you use Ragdesk. If you leave it alone for about 40 minutes, Kaggle switches it off to save resources.
- **If it stops**, click **Run All** again, wait, and paste the **new** address and key into Settings. They change every time.
- **When you're done for the day**, click the **power button** (Stop session) in Kaggle so you don't use up your 30 free hours.
- Answers can take a minute or two to finish, but you'll see the text appear as it's written.
- Your documents stay on your computer. Only your question and the few relevant passages are sent to the AI.

<details>
<summary><b>Technical details</b> (for the curious)</summary>

- The notebook runs `Qwen/Qwen3-32B-AWQ` with vLLM across both T4 GPUs (`--tensor-parallel-size 2`, fp16). If it fails to start, it falls back to `Qwen2.5-14B-Instruct-AWQ`.
- A free [Cloudflare quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/) gives it a public HTTPS address, protected by a random API key generated each session.
- To use another model, change `PRIMARY` in the notebook. Two T4s have 32 GB of VRAM and no bf16, so stick to 4-bit AWQ/GPTQ models of up to about 32B parameters.
- A "Save Version" (batch) run exits immediately on purpose, so it doesn't use GPU hours with nobody connected.
</details>

### Part C (optional): processing lots of documents on Kaggle

For a few dozen files, just drag them into Ragdesk. If you have **hundreds** of documents or many scanned pages, your computer could take hours. Kaggle's GPU does it much faster.

1. **Organise your files into folders.** Each main folder becomes a group ("collection") in Ragdesk, for example `HR_Policies` and `Product_Manuals`. Right-click each main folder and **compress it to a .zip**.
   - First rename any files that contain `&`, `+` or accented letters, or Kaggle may silently fail to upload them.
2. **Upload them to Kaggle.** Click **+ Create** and then **New Dataset**, drag in your zip files, give it a name, keep it **Private**, and click **Create**.
3. **Open the notebook.** Download `kaggle_ingest.ipynb` from this repo and import it the same way as in Part B, steps 1–2. Turn on **GPU T4 x2** and **Internet** as in step 3.
4. **Attach your documents.** On the right side, click **+ Add Input**, find your dataset, and click **+** to add it.
5. **Run it.** Click **Save Version**, then **Save & Run All**. This keeps running even if you close the tab. It takes roughly 10–30 minutes per thousand pages.
6. **Download the results.** When it finishes, open the notebook's **Output** tab and download these 3 files: `chunks.jsonl`, `embeddings.npy` and `meta.json`.
7. **Put them in Ragdesk.** Copy the 3 files into Ragdesk's `data/index` folder (create the folders if they don't exist), then restart Ragdesk (close the black window and run `python run.py` again).

Your documents now show up in Ragdesk's library, ready to ask questions about.

## Adding documents

- **In the app**: drag files or a `.zip` onto the sidebar and optionally name a collection. Processing runs in the background with a progress bar. Uploading a file with the same name replaces it.
- **Hundreds of documents**: see [Part C](#part-c-optional-processing-lots-of-documents-on-kaggle).

Supported: `.pdf .docx .pptx .ppt .txt .md .csv .xlsx .png .jpg .jpeg .webp .bmp .zip` (plus code files). `.ppt` requires LibreOffice (`soffice`) on your PATH. Spreadsheets use the first nonempty row as column headers; CSV files should be UTF-8 (with or without a BOM). XLSX formulas use cached values, not recalculation.

## Asking questions about images

Click 📎 or paste an image into the message box.

- **Default (any LLM)**: the image is read with OCR, and the extracted text is used to search your documents and is passed to the model. This works well for photos or screenshots of **printed or clearly handwritten text**.
- **Vision models** (`LLM_VISION=true`, e.g. `gpt-4o-mini`, Ollama `qwen2.5vl`, vLLM `Qwen2.5-VL`): the image itself is also sent to the model. Use this when the question depends on a **diagram, circuit, graph or table**, which OCR can't describe.

## Configuration

Every setting is optional except the LLM ones. See [`.env.example`](.env.example).

| Variable | Default | Purpose |
|---|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Ollama, `qwen3:8b` | The chat model. |
| `LLM_VISION` | `false` | Send attached images to the model. |
| `LLM_EXTRA_BODY` | — | JSON merged into each request. |
| `EMBED_MODEL` | `BAAI/bge-m3` | Multilingual embedding model. Changing it requires re-indexing. |
| `EMBED_DEVICE` | `auto` | `cpu`, `cuda` or `auto`. |
| `TOP_K` | `8` | Passages retrieved per question. |
| `CHUNK_WORDS`, `CHUNK_OVERLAP` | `350`, `50` | Chunk size for new uploads. |
| `OCR_ENABLED`, `OCR_LANGS` | `true`, `en` | EasyOCR, e.g. `en,hi`. |
| `DATA_DIR`, `INDEX_DIR` | `data`, `data/index` | Where documents and the index live. |
| `APP_PASSWORD` | — | Require a password for the UI and API. |
| `APP_NAME`, `APP_TAGLINE` | `Ragdesk`, ... | Branding shown in the UI. |
| `SYSTEM_PROMPT` | — | Extra instructions for the assistant, e.g. *"You are a support agent for Acme. Answer in Spanish."* |
| `HOST`, `PORT` | `0.0.0.0`, `8000` | Server address. |

## Using it from your phone

The server listens on your network, so any device on the same Wi-Fi can open `http://<your-pc-ip>:8000`. To reach it from anywhere, put your PC and phone on [Tailscale](https://tailscale.com) and open `http://<pc-tailscale-ip>:8000`. Set `APP_PASSWORD` if anyone else can reach the address.

## Project layout

```
ragdesk/
├── run.py                    # python run.py
├── start.bat                 # Windows one-click starter
├── Dockerfile
├── ragdesk/
│   ├── config.py             # settings from .env
│   ├── extract.py            # PDF/Office/image text extraction, OCR, chunking
│   ├── index.py              # on-disk vector index (chunks.jsonl + embeddings.npy)
│   ├── ingest.py             # background upload processing
│   ├── llm.py                # streaming OpenAI-compatible client, prompt
│   └── server.py             # FastAPI: /api/chat (SSE), /api/documents, /api/status
├── web/                      # chat UI (plain HTML/CSS/JS, no build step)
└── notebooks/
    ├── kaggle_ingest.ipynb       # bulk OCR + embedding on Kaggle GPUs
    └── kaggle_llm_server.ipynb   # free Qwen3-32B API on Kaggle
```

### API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/status` | Model status, OCR availability, index statistics. |
| `GET` | `/api/documents` | Collections, documents and active jobs. |
| `POST` | `/api/documents` | Multipart `files[]` plus `collection`. Returns a job. |
| `GET` | `/api/jobs/{id}` | Progress of an upload job. |
| `GET`/`PUT` | `/api/settings` | Read or update model, answer and branding settings (saved to `.env`). |
| `GET` | `/api/models` | Models offered by the configured endpoint. |
| `DELETE` | `/api/documents?file=...` | Remove a document from the index. |
| `POST` | `/api/chat` | `{question, collection, length, history, image}`. Returns a server-sent event stream of `sources`, `image_text`, `token`, `done` and `error` events. |

## Customizing further

- **Prompt and citation rules**: `ragdesk/llm.py` (`SYSTEM`, `LENGTHS`).
- **New file types**: add an extractor to `ragdesk/extract.py` and register its extension in `SUPPORTED`.
- **Retrieval**: `ragdesk/index.py` is a simple in-memory cosine search; swap in FAISS, Qdrant or pgvector behind the same `search()` method.
- **UI**: `web/` is plain HTML/CSS/JS with design tokens at the top of `style.css`.

Contributions are welcome. Open an issue or pull request.

## Limitations

- Answer quality depends on your documents. Poor scans and messy handwriting produce noisy OCR text.
- The index is a single NumPy matrix, which works well up to a few hundred thousand chunks.
- No user accounts. `APP_PASSWORD` is a single shared password, intended for personal or small-team use.

## License

MIT
