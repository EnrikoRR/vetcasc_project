"""
The script reads and cleans raw .csv files (veterinary substances,
human substances and extemp substances (pharmacy made), cleans the data,
produces the neccessary tables and builds the database, which allows search
by species or substance that is the right substance for the patient.
Connected to streamlit frontend, where search can be run from.
"""

import re
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

# Build paths to ensure correct file pathing
# for all OS and deployment methods
BASE_DIR = Path(__file__).resolve().parent
RAW_DATA_DIR = BASE_DIR / "raw_data"
RULES_DIR = BASE_DIR / "data" / "raw"
DB_PATH = BASE_DIR / "vetcasc.db"


# RAW DATA FILES downloaded from Ravimiamet
# Sources in README.md
VET_FILE = RAW_DATA_DIR / "vet_ravimid.csv"
HUMAN_FILE = RAW_DATA_DIR / "hum_ravimid.csv"
EXTEMP_FILE = RAW_DATA_DIR / "ekstemp_ravimid.csv"               
RESERVED_FILE = RULES_DIR / "reserved_substances.csv"
AMEG_FILE = RULES_DIR / "ameg.csv"

"""
Matching Estonian column names to English column names for database creation.
Names must be exact match, if column in raw data is renamed, then build fails.
"""
REGISTER_COLUMNS = {
    "Ravimikaart": "card_id",
    "Nimetus": "name",
    "Toimeaine nimetus": "substance",
    "Toimeaine tugevus": "strength",
    "Ravimvorm": "form",
    "Manustamisviis": "route",
    "Retseptinõude liik": "rx",
    "Müügiloa hoidja või tootja nimi": "ma_holder",
    "Müügiloa number": "ma_number",
    "Müügiloa kehtivuse lõpu kuupäev": "expiry",
}

# Merge to search by species in front-end and ATC for overview
# So main() reads it clearly
# EXTEMP column is separate it has different headers and columns
VET_COLUMNS = REGISTER_COLUMNS | {"ATC kood": "atc", "Loomaliik": "species_raw"} 
HUMAN_COLUMNS = REGISTER_COLUMNS                                                
EXTEMP_COLUMNS = {                                                               
    "Pakendikood": "packaging_code",
    "Ravimi nimetus": "name",
    "Toimeained": "substance",
    "Ravimivorm": "form",
    "Manustamisviisid": "route",
    "Pakend": "package",
}

# Create a dictionary of known spelling erros
# that we can add to if more come up in the future.
# this should be regularly checked against the data.

SPELLING_FIXES = {"predinisoloon": "prednisoloon"}

#Reads csv file and returns a pd dataframe
def read_csv_file(path, encoding, columns):
   df = pd.read_csv(
      path,
      sep=";",                                        #Ravimiamet uses ; as .csv separator
      encoding=encoding,                              #encoding is different for the EXTEMP csv, needs cp1257
      dtype=str,                                      #int (IDs) must be converted to string for str.strip() to work
      keep_default_na=False,
      usecols=list(columns),                          # Only read columns that are needed for the df
      index_col=False,                                # Do not use any column as index
   )
   df = df.rename(columns=columns)                    # Assign english names to dictionary
   return df.apply(lambda column:column.str.strip())

# Creates a standardized key for substances
# e.g. 'amoksitsiliin + klavulaanhape' will become 'amoksitsiliin+klavulaanhape'
# and 'klavulaanhape + amoksitsiliin' will also become 'amoksitsiliin+klavulaanhape'
def make_substance_key(substance):
    parts = [part.split() for part in substance.split("+")]
    return "+".join(sorted(parts))

# Splits species list on commas outside brackets only
# Uses depth to keep count of bracket open in the loop to split correctly
def split_outside_parantheses(text):
    parts = []
    current = ""
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += char
    parts.append(current.strip())
    returns [part for part in parts if part] #drops empty strings

# To cleanly remove bracketed part and the space before it
def base_species(label):
    return re.sub(r"\s*\(.*\)$", "", label).strip()


"""
Turn the raw table we created into a clean one, adding matching key,
drop authorisations that are expired and fix known typos
"""

def add_substance_key(df):
    substance = df["substance"].replace(SPELLING_FIXES)   # Fixes known typos in substance name
    return df.assign(substance=substance, substance_key=substance.map(make_substance_key))  

# Fixes date format, date read DD-MM-YYYY and written to df as YYYY-MM-DD
# Drops expired authorisations, including NaT (unlear dates are turned into NaT)
def keep_valid_authorisations(df, today):
    expiry = pd.to_datetime(df["expiry"], format="%d.%m.%Y", errors="coerce")
    valid = expiry >= pd.Timestamp(today)                                     #Today's product is valid
    df = df.assign(expiry=expiry.dt.strftime("%Y-%m-%d"))
    return df[valid]

# Reads the input csv file, cleans it and returns a dataframe with the valid rows and adds the key
def prepare_register(path, columns, today):
    raw = read_csv_file(path, encoding="utf-8-sig", columns)
    valid = keep_valid_authorisations(raw, today)
    return add_substance_key(valid), len(raw)                #Returns the two values as a tuple

def prepare_extemp_register(path):
    raw = read_csv_file(path, encoding="cp1257", EXTEMP_COLUMNS)
    return add_substance_key(raw), len(raw)                  #Returns the two values as a tuple

"""
Creates two tables that are not in the raw data but needed for search function,
so the user on the front-end can query by species

"""
def build_species_table(vet):
    species = vet[["card_id", "species_raw"]].assign(label=vet["species_raw"].map(split_outside_parantheses))
    species = species.explode("label").dropna(subset["label"])
    species = species.assign(species=species["label"].map(base_species))
    return species[["card_id", "label", "species"]].drop_duplicates()

# Table of every substance entry from all three registers
# with a flag for which register it is in
def build_substance_table(vet, human, extemp):
    sources = {"in_vet": vet, "in_human": human, "in_extemp": extemp}
    frames = []
    for source, df in sources.items():
        frames.append(df[["substance_key", "substance"]].assign(source=source))
    combined = pd.concat(frames, ignore_index=True)
    combined = combined[combined["substance_key"] != ""]
    flags = pd.crosstab(combined["substance_key"], combined["source"]) > 0
    names = combined.drop_duplicates("substance_key").set_index("substance_key")["substance"]
    table = flags.astype(int).join(names.rename("display_name"))
    return table.reset_index()

# Value containing , must be written in double quotes, e.g. ","
# (default csv, sep by ,)
def load_rule_table(path):
    rules = pd.read_csv(path, dtype=str, keep_default_na=False)
    return rules.assign(substance_key=rules["substance"].map(make_substance_key))

# Does not cover expired drugs: doripeneem, peramiviir, ribaviriin, rimantadiin and telavantsiin
def report_unmatched(extemp, vet, human):
    known = set(vet["substance_key"]) | set(human["substance_key"])              # Join vet and human lists
    unmatched = sorted(set(extemp["substance_key"]) - known)                     # Drugs in extemp only, not in vet or human
    for key in unmatched:
        print(f"  extemporaneous substance not in vet or human register: {key}")
    return unmatched
""" 
Define the schema for the SQLite database in SQL code, including tables for
veterinary products, human products, extemporaneous products, substances,
rules, and build information. The schema also includes indexes to 
optimize queries on specific columns.
"""


SCHEMA = """
CREATE TABLE vet_product (
    card_id       TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    substance     TEXT NOT NULL,
    substance_key TEXT NOT NULL,
    strength      TEXT,
    form          TEXT,
    route         TEXT,
    rx            TEXT,
    ma_holder     TEXT,
    ma_number     TEXT,
    expiry        TEXT,
    atc           TEXT,
    species_raw   TEXT
);
 
CREATE TABLE vet_species (
    card_id TEXT NOT NULL REFERENCES vet_product (card_id),
    label   TEXT NOT NULL,
    species TEXT NOT NULL
);
 
CREATE TABLE human_product (
    card_id       TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    substance     TEXT NOT NULL,
    substance_key TEXT NOT NULL,
    strength      TEXT,
    form          TEXT,
    route         TEXT,
    rx            TEXT,
    ma_holder     TEXT,
    ma_number     TEXT,
    expiry        TEXT
);
 
CREATE TABLE extemp_product (
    packaging_code TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    substance      TEXT NOT NULL,
    substance_key  TEXT NOT NULL,
    form           TEXT,
    route          TEXT,
    package        TEXT
);
 
CREATE TABLE substance (
    substance_key TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL,
    in_vet        INTEGER NOT NULL,
    in_human      INTEGER NOT NULL,
    in_extemp     INTEGER NOT NULL
);
 
CREATE TABLE rule_reserved (
    substance_key TEXT PRIMARY KEY,
    substance     TEXT NOT NULL,
    class         TEXT NOT NULL,
    regulation    TEXT NOT NULL,
    source        TEXT NOT NULL
);
 
CREATE TABLE rule_ameg (
    substance_key TEXT PRIMARY KEY,
    substance     TEXT NOT NULL,
    category      TEXT NOT NULL,
    class         TEXT NOT NULL,
    source        TEXT NOT NULL
);
 
CREATE TABLE build_info (
    source    TEXT PRIMARY KEY,
    rows_read INTEGER NOT NULL,
    rows_kept INTEGER NOT NULL,
    built_on  TEXT NOT NULL
);
 
CREATE INDEX ix_vet_product_key ON vet_product (substance_key);
CREATE INDEX ix_human_product_key ON human_product (substance_key);
CREATE INDEX ix_extemp_product_key ON extemp_product (substance_key);
CREATE INDEX ix_vet_species_species ON vet_species (species);
CREATE INDEX ix_vet_species_card ON vet_species (card_id);
"""
# If df.to_sql crashes than last successful database persists
# Only overwritten by new db, if all tables are filled
def write_database(db_path, tables):
    tmp_path = db_path.with_suffix(".tmp")
    if tmp_path.exists():
        tmp_path.unlink()                          # Remove the temporary file if it exists
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")  # Toggle REFERENCES check for each connection
        conn.executescript(SCHEMA)                 # Create the database schema
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="append", index=False) 
    finally:
        conn.close()
    tmp_path.replace(db_path)                      # Rename the temporary file to the final database path; only if all before succeeds

"""
Runs the functions for reading in the raw data, cleaning the raw data,
build the species and substance tables, load the rules. Runs the check on
the pharmacy names, records the build and writes the database. Prints
the summary of the run.
"""
def main():
    today = date.today()

    # Prepares the three sources of data before any tables are built
    vet, vet_read = prepare_register(VET_FILE, VET_COLUMNS, today)
    human, human_read = prepare_register(HUMAN_FILE, HUMAN_COLUMNS, today)
    extemp, extemp_read = prepare_extemp(EXTEMP_FILE)

    #Builds all three tables
    species = build_species_table(vet)
    substances = build_substance_table(vet, human, extemp)
    reserved = load_rule_table(RESERVED_FILE)
    # ameg = load_rule_table(AMEG_FILE)

    print("Checking extemporaneous substances: ")
    report_unmatched(extemp, vet, human)

    # Turns the list of dictionaries into rows, each dictionary becomes one row
    build_info = pd.DataFrame(
        [
            {"source": VET_FILE.name, "rows_read" : vet_read, "rows_kept" : len(vet)},
            {"source": HUMAN_FILE.name, "rows_read" : human_read, "rows_kept" : len(human)},
            {"source": EXTEMP_FILE.name, "rows_read": extemp_read, "rows_kept": len(extemp)},
            {"source": RESERVED_FILE.name, "rows_read": len(reserved), "rows_kept": len(reserved)},
           #{"source": AMEG_FILE.name, "rows_read": len(ameg), "rows_kept": len(ameg)},
        ]
    ).assign(built_on=today.isoformat()) # Same date for all rows


    # Keys must match the table names in SCHEMA, values are the tables that need to be written
    tables = {
        "vet_product" : vet,
        "vet_species" : species,
        "human_product" : human,
        "extemp_product" : extemp,
        "substance" : substances,
        "rule_reserved" : reserved[["substance_key", "substance", "class", "regulation", "source"]],
    #   "rule_ameg": ameg[["substance_key", "substance", "category", "class", "source"]],
        "build_info": build_info,
    }

    # Writes the database and then the report of the build
    write_database(DB_PATH, tables)

    print(f"Built {DB_PATH.name} on {today.isoformat()}:")
    for name, df in tables.items():
        print(f" {name:15} {len(df):6} rows")

if __name == "__main__":
    main()