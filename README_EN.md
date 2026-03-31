# Medical Insurance Reconciliation Shadow Ledger Generator

## Project Overview

The Medical Insurance Reconciliation Shadow Ledger Generator is an innovative auxiliary tool for medical insurance reconciliation. Its core approach is to **reverse-infer the expected hospital-side data from the settlement data returned by the insurance platform**, compare it with the actual hospital-side data, and output a difference report.

Traditional medical insurance reconciliation can only detect surface-level differences between "hospital-side data vs. insurance platform returned data", but this tool can:
- **Detect insurance platform system errors** (platform calculation errors, data transmission loss)
- **Detect interface bugs** (data loss, field truncation, encoding misalignment)
- **Detect data silo issues** (reconciliation interruption due to missing data from one party)
- **Assist in recovering unreasonable deductions**

Core value: **Transforming "the insurance says I'm wrong" into evidence chains for "the insurance may be wrong".**

## Core Features

- **Reverse Inference Engine**: Based on insurance returned amounts and subjects, infer what data the hospital "should have"
- **Difference Comparison Engine**: Field-level item-by-item comparison, quantifying difference magnitudes
- **Anomaly Classification Engine**: Classify differences as HOSPITAL_ERROR / PLATFORM_ERROR / INTERFACE_BUG / MAPPING_AMBIGUOUS, etc.
- **Multi-format Reports**: CLI summary / JSON structured export / HTML visualization report

## Tech Stack

- Python 3.x
- pandas: Data processing
- Jinja2: HTML templates
- python-dotenv: Environment variables

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Prepare Data

This tool requires the following data files:

| File | Description |
|------|-------------|
| hospital_charges.csv | Hospital-side settlement records |
| insurance_platform_return.csv | Insurance platform returned data |
| code_mapping.csv | Hospital-insurance code mapping table |
| settlement_history.csv | Historical settlement comparison records |

Sample data is located in the `data/` directory.

### Run Reconciliation

**CLI Mode (default)**:
```bash
python run.py --hospital-data data/hospital_charges.csv --insurance-data data/insurance_platform_return.csv --mapping-data data/code_mapping.csv --history-data data/settlement_history.csv --output-format cli
```

**JSON Export**:
```bash
python run.py --hospital-data data/hospital_charges.csv --insurance-data data/insurance_platform_return.csv --mapping-data data/code_mapping.csv --history-data data/settlement_history.csv --output-format json --output-path output/diff_report.json
```

**HTML Report**:
```bash
python run.py --hospital-data data/hospital_charges.csv --insurance-data data/insurance_platform_return.csv --mapping-data data/code_mapping.csv --history-data data/settlement_history.csv --output-format html --output-path output/diff_report.html
```

## Output Field Description

### Difference Categories

| Category Code | Description | Handling Recommendation |
|---------------|-------------|--------------------------|
| HOSPITAL_ERROR | Hospital-side billing error | Correct hospital-side data |
| PLATFORM_ERROR | Insurance platform processing error | File an appeal |
| INTERFACE_BUG | Interface transmission error | Contact IT department to troubleshoot interface |
| MAPPING_AMBIGUOUS | Code mapping ambiguity | Verify code mapping table |
| DATA_MISSING | Data missing | Supplement missing records |
| AMOUNT_MISMATCH | Amount discrepancy | Verify billing rules |

### How to Interpret "Suspected Insurance Platform Error"

When the system detects the following conditions, it will mark as `PLATFORM_ERROR`:

1. **Amount anomaly**: The deviation between the insurance approved amount and historical baseline exceeds the threshold
2. **Data loss**: Records exist on the hospital side but are missing in the insurance returned data
3. **Code misalignment**: The insurance returned code cannot be mapped to any known hospital-side code

**Note**: Marking as `PLATFORM_ERROR` only means "manual review is recommended", not "the insurance is definitely wrong".

## Project Structure

```
shadow-ledger-generator/
├── README.md
├── .gitignore
├── requirements.txt
├── run.py
├── CHANGELOG.md
├── buymeacoffee.png
├── src/
│   ├── __init__.py
│   ├── data_loader.py          # Hospital-side data loader
│   ├── insurance_return_loader.py  # Insurance return loader
│   ├── code_mapping_manager.py  # Code mapping manager
│   ├── shadow_ledger_engine.py # Reverse inference engine
│   ├── diff_comparison_engine.py  # Difference comparison engine
│   ├── anomaly_classifier.py   # Anomaly classification engine
│   ├── cli_reporter.py         # CLI reporter
│   ├── json_exporter.py        # JSON exporter
│   ├── html_reporter.py        # HTML reporter
│   └── logger.py               # Logging utility
├── data/                       # Sample data
├── sample_configs/             # Sample configurations
├── templates/                  # HTML templates
└── output/                     # Output directory
```

## Configuration Guide

### Environment Variables (.env)

```bash
HOSPITAL_DATA_PATH=data/hospital_charges.csv
INSURANCE_RETURN_PATH=data/insurance_platform_return.csv
MAPPING_PATH=data/code_mapping.csv
HISTORY_PATH=data/settlement_history.csv
```

### Code Mapping Rules

Maintain the mapping between hospital-side subject codes and insurance platform catalog codes in `code_mapping.csv`.

### How to Configure Real Data Sources

This tool supports specifying real data sources via configuration files or environment variables.

#### Method 1: Using .env File (Recommended)

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```

2. Edit the `.env` file and fill in the real data paths:
   ```bash
   HOSPITAL_DATA_PATH=/path/to/your/hospital_charges.csv
   INSURANCE_RETURN_PATH=/path/to/your/insurance_platform_return.csv
   MAPPING_PATH=/path/to/your/code_mapping.csv
   HISTORY_PATH=/path/to/your/settlement_history.csv
   ```

3. Run the program (no need to specify parameters each time):
   ```bash
   python run.py
   ```

#### Method 2: Using config.yaml Configuration File

1. Edit `sample_configs/config.yaml` and modify the data file paths:
   ```yaml
   data:
     hospital_charges: "/path/to/your/hospital_charges.csv"
     insurance_return: "/path/to/your/insurance_platform_return.csv"
     code_mapping: "/path/to/your/code_mapping.csv"
     settlement_history: "/path/to/your/settlement_history.csv"
   ```

2. Copy as the official configuration file:
   ```bash
   cp sample_configs/config.yaml config.yaml
   ```

#### Method 3: Command Line Arguments

Directly specify all data file paths via command line:

```bash
python run.py \
  --hospital-data /path/to/hospital_charges.csv \
  --insurance-data /path/to/insurance_platform_return.csv \
  --mapping-data /path/to/code_mapping.csv \
  --history-data /path/to/settlement_history.csv \
  --output-format html \
  --output-path output/report.html
```

#### Department Mapping Configuration

To configure the mapping between department codes and insurance system, edit `sample_configs/dept_mapping.json`, or create a new mapping table based on its format.

#### Data File Format Requirements

| File | Required Fields | Description |
|------|-----------------|-------------|
| hospital_charges.csv | record_id, patient_id, inpatient_id, item_code, total_amount, charge_time | Hospital-side settlement records |
| insurance_platform_return.csv | upload_seq, inpatient_id, uploaded_amount, reviewed_amount | Insurance platform returned |
| code_mapping.csv | hospital_item_code, insurance_item_code | Code mapping table |
| settlement_history.csv | seq, inpatient_id, hospital_upload_amount, insurance_approved_amount | Historical settlement records |

## License

MIT License
