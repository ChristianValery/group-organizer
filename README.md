# Group Organizer / Seating Arrangement Tool

[![Tests](https://github.com/ChristianValery/group-organizer/actions/workflows/tests.yml/badge.svg)](https://github.com/ChristianValery/group-organizer/actions/workflows/tests.yml)

The **Group Organizer / Seating Arrangement Tool** is a web application designed to streamline the process of creating seating arrangements or group assignments based on user-provided data. It uses a constraint solver to find a seating plan that respects who must sit together and who must sit apart.

## Table of Contents

- [Key Features](#key-features)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Usage Guide](#usage-guide)
- [Tests](#tests)
- [Dependencies](#dependencies)
- [Contributing](#contributing)
- [License](#license)
- [Mathematical Model](#mathematical-model)

## Key Features

- **Excel File Upload**: Effortlessly upload `.xlsx` files containing attendees' names and compatibility constraints.
- **Customizable Seating**: Specify the number of seats per table/group to tailor the arrangement to your needs.
- **Automated Arrangement**: Generate seating plans that respect all constraints, or learn that the constraints contradict each other.
- **User-Friendly Interface**: Built with Streamlit for an interactive and intuitive frontend experience.
- **Separate Backend**: The seating plans are computed by a FastAPI service, independent of the interface.

## Project Structure

```
group-organizer/
├── .github/workflows/
│   └── tests.yml
├── backend/
│   ├── main.py
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── database/
│   │   └── [SQLite database files]
│   └── utils/
│       ├── excel_handler.py
│       ├── openspace.py
│       ├── partition.py
│       ├── seat.py
│       └── table.py
├── frontend/
│   ├── app.py
│   ├── Dockerfile
│   ├── requirements.txt
│   └── files/
│       └── [Excel file templates]
├── tests/
│   └── [Test files]
├── docker-compose.yml
├── LICENSE
└── README.md
```

## Getting Started

### Prerequisites

- Install **Docker** and **Docker Compose**.
- **Python 3.12** is only needed to run the tests without Docker.

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/ChristianValery/group-organizer.git
   cd group-organizer
   ```
2. Build and run the application using Docker Compose:
   ```bash
   docker-compose up --build
   ```

## Usage Guide

1. Open your web browser and navigate to `http://localhost:8501`.
2. Upload your `.xlsx` file containing attendee information and seating constraints.
3. Define the desired number of seats per table or group.
4. Generate the seating plan and download it in Excel format.

The uploaded file is not kept. The generated plan is available for 24 hours; expired plans are deleted the next time the tool is used.

## Tests

From the project root, in a virtual environment:

```bash
python -m pip install -r backend/requirements.txt -r frontend/requirements.txt
python -m unittest discover -s tests -t .
```

The same tests run on GitHub at each push to `main` and on each pull request. GitHub also builds the Docker images, starts the application and creates a plan with it.

## Dependencies

- **Backend**: FastAPI, along with other libraries listed in `backend/requirements.txt`.
- **Frontend**: Streamlit, along with other libraries listed in `frontend/requirements.txt`.

## Contributing

We welcome contributions to enhance this tool. Here’s how you can help:

1. Fork the repository.
2. Create a branch for your feature (`git checkout -b feature/YourFeature`).
3. Commit your modifications (`git commit -am 'Add feature'`).
4. Push to your branch (`git push origin feature/YourFeature`).
5. Submit a Pull Request for review.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file.

## Mathematical Model

The seating arrangement problem is modeled as a Constraint Satisfaction Problem (CSP) and solved using the CP-SAT solver from Google OR-Tools. The people are partitioned into groups under these constraints:

- each person belongs to exactly one group;
- no group is empty or exceeds the table capacity;
- the two people of a compatible pair are in the same group;
- the two people of an incompatible pair are in different groups.

The solver first tries the smallest possible number of tables, then adds one table at a time until a solution exists. It looks for a valid plan, not for the best one: all valid plans with the same number of tables are considered equal.

The search is limited to 20 seconds. Beyond that, a simple first-fit method provides a plan that still respects every constraint, but may use more tables than necessary. If the constraints contradict each other, or if people who must sit together exceed the capacity of a table, the tool reports that no plan is possible.
