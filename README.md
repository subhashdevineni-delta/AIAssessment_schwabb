# Course Waitlist Service (Python Assessment Deliverable)

A focused, thread-safe Python service slice implementing single-offering enrollment, dropping, and FIFO waitlist promotion with zero third-party runtime dependencies.

## Project Structure

```text
course-waitlist-assessment/
├── pyproject.toml
├── README.md
├── DESIGN_SPEC.md
├── AI_USE_RECORD.md
├── LIMITATIONS_AND_RISKS.md
├── sample_commands.json
├── src/
│   └── course_waitlist/
│       ├── __init__.py
│       ├── models.py
│       ├── service.py
│       └── cli.py
└── tests/
    └── test_waitlist.py
```

## Setup & Prerequisites

- **Python**: 3.10 or higher
- **External Dependencies**: None (uses Python standard library only)

## Running Sample Input

Run the CLI against the included `sample_commands.json` file:

```bash
PYTHONPATH=src python3 -m course_waitlist.cli --input sample_commands.json
```

Or run interactively via `stdin`:

```bash
PYTHONPATH=src python3 -m course_waitlist.cli --offering-id CS-301 --capacity 2 --prerequisites CS-101,MATH-101
```

Interactive commands:
- `REGISTER <learner_id> [prereq1,prereq2]`
- `ENROLL <learner_id>`
- `DROP <learner_id>`
- `STATUS`
- `EXIT`

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
