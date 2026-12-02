# VetCasc – veterinary medicine cascade helper for veterinary medicine 

VetCasc shows a veterinarian which medicines may be used for an animal in Estonia when no medicine is authorised for that species, following the order of the EU "cascade" rule. It is built with companion animal vets and veterinary students in mind.

## Authors

- Enriko Robin Raidjõe – data processing and database (`build_db.py`, `vetcasc.db`)
- Tiina Soots – Streamlit app and charts (`app.py`, `charts.py`)

University of Tartu, Python programming course, 2026.

## What the program does

When no veterinary medicine is authorised for a species and condition, Regulation (EU) 2019/6, Article 112 lets a vet use other medicines in a fixed order. VetCasc 1.0 takes a species and an active substance and lists, step by step:

1. Veterinary medicines authorised in Estonia for this species
2. Veterinary medicines authorised in Estonia for other species
3. Human medicines authorised in Estonia
4. Standard pharmacy-made (extemporaneous) medicines listed in the register

Substances reserved for human use by Regulation (EU) 2022/1255 (certain antibiotics and antivirals) are flagged, because they may not be used in animals at any step.

Combination products are treated as one medicine: `amoksitsilliin+klavulaanhape`.

**Limitations.** The register data has no indications and no information on whether a product is actually on sale, so VetCasc cannot decide whether the cascade applies to a case. It shows what is authorised; the decision stays with the veterinarian. Medicines authorised only in other EU countries are not included; see the [EU veterinary medicines database](https://medicines.health.europa.eu/veterinary). A vet may also prescribe pharmacy-made medicines that are not on the register's standard list.

## Requirements

- Python 3.11 or newer
- The packages in `requirements.txt` (pandas, Matplotlib, Streamlit)
- The three register CSV files described below

## Project structure

```
vetcasc/
├── build_db.py                 builds vetcasc.db from the CSV files
├── app.py                      Streamlit app
├── charts.py                   Matplotlib charts used by the app
├── requirements.txt
├── vetcasc.db                  built database (output of build_db.py)
├── ai_log.txt                  log of AI tool use
└── data/
    ├── raw/                    register downloads, never edited by hand
    │   ├── vet_ravimid.csv
    │   ├── hum_ravimid.csv
    │   └── ekstemp_ravimid.csv
    └── rules/                  rule tables maintained by the authors
        ├── reserved_substances.csv
        └── ameg.csv            Coming soon
```

## Getting the data

All three files come from the Estonian medicines register, [ravimiregister.ee](https://www.ravimiregister.ee/), run by the State Agency of Medicines (Ravimiamet). Save them in `data/raw/` with exactly these names:

| File | How to download |
|---|---|
| `vet_ravimid.csv` | [Public downloads](https://www.ravimiregister.ee/?pv=PublicDownloads) → veterinary medicines CSV |
| `hum_ravimid.csv` | [Public downloads](https://www.ravimiregister.ee/?pv=PublicDownloads) → human medicines CSV |
| `ravimid.csv` | [Estonian-language search page](https://www.ravimiregister.ee/publichomepage.aspx) → choose **Ekstemporaalsed ravimid** → search with an empty search field → download the result as CSV → rename the file |

Use the **Estonian** page for the extemporaneous file. The English page gives English ingredient names, which do not match the other two files, and the build stops with a `ValueError`.

## Setup

Open a terminal in the project folder and create a virtual environment:

```
python -m venv .venv
```

Activate it:

- Windows (PowerShell): `.venv\Scripts\Activate.ps1`
- Windows (cmd): `.venv\Scripts\activate.bat`
- macOS / Linux: `source .venv/bin/activate`

Install the packages:

```
pip install -r requirements.txt
```

## Building the database

```
python build_db.py
```

The script reads the three CSV files and the rule tables, keeps only currently valid authorisations, and writes `vetcasc.db`. Expected output (counts change over time as authorisations expire):

```
Checking extemporaneous substances:
  extemporaneous substance not in vet or human register: flekainiid
  extemporaneous substance not in vet or human register: väävel
Built vetcasc.db on 2026-11-28:
  vet_product       1594 rows
  vet_species       2888 rows
  human_product     8375 rows
  extemp_product     114 rows
  substance         1983 rows
  rule_reserved       31 rows
  rule_ameg            0 rows
  build_info           5 rows
```

The two listed substances are expected: flecainide has no valid human product, and sulfur ointment appears only in the extemporaneous list.

Run the script again after downloading new files. If the build fails, the previous `vetcasc.db` is left unchanged.

| Error | Likely cause |
|---|---|
| `ModuleNotFoundError: No module named 'pandas'` | The virtual environment is not activated, or the packages are not installed |
| `FileNotFoundError` | A file is missing from `data/raw/` or has a different name |
| `ValueError: Usecols do not match columns` | The English extemporaneous export was used, or the register renamed a column |
| `PermissionError` at the end (Windows) | `vetcasc.db` is open in another program, such as the running app; close it and run again |

## Running the app


```
streamlit run app.py
```

Streamlit opens the app in the browser. Choose a species and an active substance in the sidebar; the four cascade steps appear with a product table each, and reserved substances are flagged.

## Running with Docker
```
  docker build -t vetcasc .
  docker run --rm -p 8501:8501 vetcasc
```
## Maintaining the rule tables

- `data/rules/reserved_substances.csv` lists substances reserved for human use under Regulation (EU) 2022/1255, written as the registers spell them. Check it against the regulation's annex after each new download: a newly authorised reserved medicine is not flagged until it is added.
- `data/rules/ameg.csv` (optional, currently empty) is for EMA's antibiotic categories (AMEG).
- Fix spelling mistakes found in the register in `SPELLING_FIXES` in `build_db.py`, not in the downloaded files.

## Data sources and references

- [Ravimiregister](https://www.ravimiregister.ee/) – Estonian medicines register (State Agency of Medicines)
- [Regulation (EU) 2019/6](https://eur-lex.europa.eu/eli/reg/2019/6/oj/eng) – veterinary medicinal products, Article 112 (the cascade)
- [Commission Implementing Regulation (EU) 2022/1255](https://eur-lex.europa.eu/eli/reg_impl/2022/1255/oj/eng) – antimicrobials reserved for humans

## Use of AI tools

AI tools were used during the project; `AI_log_Enriko.txt` lists what they were used for.
