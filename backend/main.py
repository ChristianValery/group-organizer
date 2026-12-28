"""
This module defines the FastAPI application and the endpoints for uploading
and downloading seating arrangements. It uses SQLite to store the seating
arrangements. The uploaded Excel files are not kept.

The application uses SQLAlchemy to interact with the SQLite database and
Pydantic to define the data models. The endpoints are defined using FastAPI
decorators.

The upload endpoint accepts an Excel file and processes it to generate a
seating arrangement. It stores the session ID and the seating plan in the
SQLite database.

The download endpoint accepts a session ID and retrieves the seating plan
from the database. It builds the Excel file in memory and returns it.

The delete endpoint accepts a session ID and deletes the seating plan from
the database. Plans older than `PLAN_LIFETIME` are deleted at each upload and
download.

The application uses the `process_file` and `write_file` functions from the
`utils.excel_handler` module to process the Excel files.

The `Openspace` class from the `utils.openspace` module is used to generate
the seating arrangements.

The database schema is defined using the `SeatingSession` class, which
represents the seating sessions table in the database.

The application uses a SQLite database stored in a file called `seating.db`.
The database is created using SQLAlchemy and the `create_engine` function.

The application uses a `SessionLocal` object to interact with the database.
The `Base` object is used to create the table if it doesn't exist.

The `safely_delete_file` function is used to safely delete files, handling
exceptions such as `PermissionError` and `FileNotFoundError`.

The `upload_excel` endpoint uploads an Excel file, processes it to generate
a seating arrangement, and stores the session ID and the seating plan in the
SQLite database.

The `download_seating` endpoint downloads the seating arrangement as an Excel
file using the session ID. It retrieves the seating plan from the database
and builds the file in memory.

To run the application, execute the following command from the `backend` directory:
```
$ uvicorn main:app --reload
```	
"""


from typing import Dict
import io
import os
import uuid
from tempfile import NamedTemporaryFile
from datetime import datetime, timedelta

from fastapi import FastAPI, File, Query, UploadFile, HTTPException
from fastapi.responses import Response

from sqlalchemy import create_engine, Column, String, JSON, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Session, sessionmaker

from utils.excel_handler import process_file, write_file
from utils.partition import partition_people
from utils.openspace import Openspace


# Use a SQLite database for storing the seating arrangements
# The database URL is a file path to the SQLite database
DATABASE_URL = "sqlite:///database/seating.db"

# The plans contain names, so they are only kept long enough to be downloaded
PLAN_LIFETIME = timedelta(hours=24)

# SQLite creates the file but not its directory, which is absent from a fresh clone
os.makedirs("database", exist_ok=True)

# SQLite requires a special flag for multithreading
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Define the model for seating sessions
class SeatingSession(Base):
    """
    Class to represent the seating sessions table in the database.
    """
    __tablename__ = "seating_sessions"
    session_id = Column(String, primary_key=True, index=True)
    seating_plan = Column(JSON) # Store the seating plan as JSON
    create_at = Column(DateTime, default=datetime.now()) # Store the creation time


# Create the table if it doesn't exist
Base.metadata.create_all(bind=engine)


# Create the FastAPI application
app = FastAPI()


def delete_expired_plans(db: Session) -> None:
    """
    Deletes the seating plans older than PLAN_LIFETIME.
    """
    db.query(SeatingSession).filter(
        SeatingSession.create_at < datetime.now() - PLAN_LIFETIME).delete()
    db.commit()


def safely_delete_file(file_path: str):
    """
    Safely deletes a file at the given path.

    Parameters:
    -----------
    file_path : str
        The path to the file to delete.

    Returns:
    --------
    None
    """
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except PermissionError as e:
        # Attempt to close any handles to the file or retry
        # Additional handling could involve logging or exponential backoff
        print(f"PermissionError while deleting {file_path}. Details: {e}")
    except FileNotFoundError as e:
        print(
            f"FileNotFoundError: the file {file_path} was not found. Details: {e}")
    except OSError as e:
        # Handle other OSError exceptions (e.g., file in use on Windows)
        print(f"OSError while deleting {file_path}. Details: {e}")


@app.post("/upload/", response_model=Dict)
async def upload_excel(
    table_capacity: int = Query(4, ge=1),
    file: UploadFile = File(...),
) -> Dict:
    """
    Uploads an Excel file, processes it to generate a seating arrangement,
    and stores the session ID and the seating plan in the SQLite database.
    The uploaded file is deleted once processed.
    """
    db = SessionLocal()
    delete_expired_plans(db)
    db.close()

    contents = await file.read()
    # Save uploaded file temporarily. It is closed before use, because Windows
    # cannot delete an open file.
    with NamedTemporaryFile(suffix=".xlsx", delete=False) as temp_file:
        temp_file.write(contents)

    try:
        success, data = process_file(temp_file.name)
        if success:
            person_names = data["person_names"]
            compatible_tuples = data["compatible_tuples"]
            incompatible_tuples = data["incompatible_tuples"]

            partition = partition_people(
                person_names, compatible_tuples, incompatible_tuples, table_capacity)

            # The constraints may require more tables than the strict minimum
            open_space = Openspace(num_tables=len(partition),
                                   table_capacity=table_capacity)

            if partition:
                try:
                    open_space.organize_seating(partition)
                    seating_data = open_space.display_seating()

                    # Generate a unique session ID
                    session_id = str(uuid.uuid4())

                    # Store the data in SQLite
                    db = SessionLocal()
                    db_session = SeatingSession(
                        session_id=session_id,
                        seating_plan=seating_data, # save seating plan as JSON
                        create_at=datetime.now() # save the creation time
                    )
                    db.add(db_session)
                    db.commit()
                    db.refresh(db_session)
                    db.close()

                    return {"status": True, "session_id": session_id}
                except ValueError as e:
                    return {"status": False, "message": str(e)}
            else:
                return {"status": False,
                        "message": "No seating arrangement possible with theses compatibility constraints."}
        else:
            return {"status": False, "message": "Error processing file."}
    finally:
        safely_delete_file(temp_file.name)


@app.get("/download/")
async def download_seating(session_id: str) -> Response:
    """
    Downloads the seating arrangement as an Excel file using the session ID.
    It retrieves the seating plan from the database and builds the Excel file in
    memory, so that no copy is left on the disk.
    """
    db = SessionLocal()
    delete_expired_plans(db)
    session_record = db.get(SeatingSession, session_id)
    db.close()
    if not session_record:
        raise HTTPException(
            status_code=404, detail="No seating arrangement available.")

    buffer = io.BytesIO()
    write_file(buffer, session_record.seating_plan)
    file_name = f"seating_arrangement_{session_id}.xlsx"
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'})


@app.delete("/delete/", response_model=Dict)
async def delete_seating_plan(session_id: str) -> Dict:
    """
    Deletes the seating plan from the database using the session ID, without
    waiting for its expiry.
    """
    db = SessionLocal()
    deleted = db.query(SeatingSession).filter(
        SeatingSession.session_id == session_id).delete()
    db.commit()
    db.close()

    if not deleted:
        raise HTTPException(
            status_code=404, detail="Seating arrangement not found.")
    return {"status": True, "message": "Seating plan deleted successfully."}
