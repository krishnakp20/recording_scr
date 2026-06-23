import pymysql
import requests
from io import BytesIO
from mutagen.mp3 import MP3
from config import *

# ------------------------------------
# SOURCE DB (ViciBox)
# ------------------------------------
source = pymysql.connect(
    cursorclass=pymysql.cursors.DictCursor,
    **SOURCE_DB
)

# ------------------------------------
# DEST DB (Reporting Server)
# ------------------------------------
dest = pymysql.connect(
    cursorclass=pymysql.cursors.DictCursor,
    **DEST_DB
)

src = source.cursor()
dst = dest.cursor()


# ------------------------------------
# GET LAST PROCESSED RECORDING ID
# ------------------------------------
def get_last_id():
    dst.execute(
        "SELECT last_recording_id FROM sync_status WHERE id=1"
    )
    row = dst.fetchone()

    if not row:
        return 0

    return row["last_recording_id"] or 0


# ------------------------------------
# SAVE LAST PROCESSED RECORDING ID
# ------------------------------------
def save_last_id(recording_id):
    dst.execute(
        """
        UPDATE sync_status
        SET last_recording_id=%s
        WHERE id=1
        """,
        (recording_id,)
    )
    dest.commit()


# ------------------------------------
# GET MP3 DURATION
# ------------------------------------
def get_mp3_duration(url):
    try:
        r = requests.get(url, timeout=30)

        if r.status_code != 200:
            return None

        audio = MP3(BytesIO(r.content))

        return round(audio.info.length)

    except Exception:
        return None


# ------------------------------------
# FETCH ONE BATCH ONLY
# ------------------------------------
last_id = get_last_id()

print(f"Starting from recording_id > {last_id}")

src.execute(
    """
    SELECT DISTINCT r.*
    FROM vicidial_closer_log v
    INNER JOIN recording_log r
        ON v.lead_id = r.lead_id
       AND v.user = r.user
    WHERE v.call_date >= '2026-04-22'
      AND v.campaign_id IN ('Sotrue_IN','Sotrue_IN2')
      AND v.user <> 'VDCL'
      AND r.recording_id > %s
    ORDER BY r.recording_id
    LIMIT %s
    """,
    (last_id, BATCH_SIZE)
)

rows = src.fetchall()

if not rows:
    print("No more records found.")
    source.close()
    dest.close()
    exit()

print(f"Fetched {len(rows)} records")

# ------------------------------------
# PROCESS RECORDS
# ------------------------------------
for row in rows:

    try:

        date_folder = row["start_time"].strftime("%Y%m%d")

        mp3_url = (
            f"http://192.168.10.3/"
            f"192_168_10_5/"
            f"{date_folder}/"
            f"{row['filename']}-all.mp3"
        )

        actual_duration = get_mp3_duration(mp3_url)

        original_duration = row["length_in_sec"]

        row["original_length_in_sec"] = original_duration

        if actual_duration:
            row["length_in_sec"] = actual_duration

        columns = list(row.keys())

        sql = f"""
        REPLACE INTO recording_log_audio
        ({','.join(columns)})
        VALUES
        ({','.join(['%s'] * len(columns))})
        """

        values = [row[c] for c in columns]

        dst.execute(sql, values)

        save_last_id(row["recording_id"])

        print(
            f"ID={row['recording_id']} | "
            f"Old={original_duration} | "
            f"Actual={actual_duration}"
        )

    except Exception as e:

        print(
            f"ERROR ID={row['recording_id']} : {e}"
        )

# ------------------------------------
# COMMIT & CLOSE
# ------------------------------------
dest.commit()

source.close()
dest.close()

print(
    f"Batch Completed. Processed {len(rows)} records."
)