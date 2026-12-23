"""
Reefer DataLine Log Editor (Streamlit Backend)
==============================================
Aplikasi lokal berbasis Python + Streamlit untuk mengedit file log DataLine (.txt)
dengan fitur lengkap:
- Upload file .txt, paste teks manual, atau muat contoh log
- Deteksi otomatis tanggal, nomor kontainer, nomor serial, dan jam mesin awal
- Pengaturan global (ganti kontainer, ganti serial, geser tanggal, bersihkan blok
  Defrost, hapus Pre-Trip & Probe Test, tambah High Speed Evaps setelah Power On,
  tambah Alarm Shutdown setelah Alarm Custom, atur ulang Compressor & Operating Hours)
- Tabel interaktif per tanggal + aksi cepat terapkan ke rentang tanggal
- Custom Compressor & Operating Hours per tanggal
- Aturan khusus bebas tanggal & rentang jam (Override)
- Preview hasil, ringkasan statistik, dan download file .txt

Cara menjalankan:
    pip install streamlit pandas
    streamlit run app_reefer.py
"""

import re
import random
from datetime import datetime, timedelta
import pandas as pd
import streamlit as st

# =============================================================================
# KONFIGURASI HALAMAN & KONSTANTA
# =============================================================================
st.set_page_config(
    page_title="Reefer DataLine Log Editor",
    page_icon="❄️",
    layout="wide",
)

DATE_REGEX_GLOBAL = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{2},\s+\d{4}\b"
)
DATE_LINE_REGEX = re.compile(
    r"^((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{2},\s+\d{4})\s*$"
)
POLA_SUHU = re.compile(r"^(\d{2}:\d{2})\s+(-?\d+\.\d{2})\s+(-?\d+\.\d{2})\s*$")
POLA_ALARM = re.compile(r"^(\d{2}:\d{2})\s+(?:Controller|DataCorder)\s+Alarms:\s*(.*)$")
POLA_HOURS = re.compile(
    r"^(\s*Compressor Hours\s*=\s*)(\d+)(,\s*Operating Hours\s*=\s*)(\d+)(.*)$"
)
POLA_DEFROST_INIT = re.compile(r"^(\d{2}:\d{2}\s+)Defrost Initiated.*$")
POLA_PRETRIP_PROBE = re.compile(
    r"^\d{2}:\d{2}\s+(?:Manual Pre-Trip|Operating Mode Changed to Pretrip|Pre-Trip Test|P\d+-\d+|P\d+\s+Probe Test)",
    re.IGNORECASE,
)
POLA_POWER_ON = re.compile(
    r"^(\d{2}:\d{2}\s+)Power On\s*\(Battery Not Present\).*$",
    re.IGNORECASE,
)

ALARM_MODES = [
    "Biarkan Asli",
    "Selang-seling (Semua Alarm)",
    "Selang-seling (53 saja)",
    "Alarm 15 (Loss Cooling)",
    "Ganti 53 -> Custom",
]

TIME_ALARM_MODES = ["Ikuti Aturan Tanggal"] + ALARM_MODES

TIME_TEMP_MODES = [
    "Ikuti Aturan Tanggal",
    "Biarkan Asli",
    "Selisih Manual",
    "Otomatis Alarm 15 (-1/-2)",
]

TIME_RETAIR_MODES = [
    "Ikuti Aturan Tanggal",
    "Geser (+/-)",
    "Set Nilai Tetap",
]

SAMPLE_LOG = """        Sensor and Event Report For RPTU2500330
                Aug 01, 2026 to Aug 04, 2026
System Configuration at the Time of Interrogation:

Interrogated On Dec 02, 2026
Extracted By DataLine Rev 3.11.0

Controller Software :5154
Controller Serial #:04321264

Temperature Units:Centigrade
________________________________________________________
Aug 01, 2026
Setpoint:-25.00, O2:OFF, CO2:OFF, Container: RPTU2500330, Serial: 04321264

Time   SupAir  RetAir 
01:00  30.00   -3.00  
02:00  30.00   -2.00  
03:00  30.00   -4.00  
Time  Event Data
00:00 Controller Alarms: 53-Battery Pack Failure
00:00 Compressor & Unit Operating Hours - Activated at Midnight
      Compressor Hours = 43890, Operating Hours = 44020
00:45 Power On (Battery Not Present)
01:00 Controller Alarms: 53-Battery Pack Failure
01:38 Defrost Initiated Due to Delta Temp
01:38 Operating Mode Changed to Defrost 
02:00 Controller Alarms: 53-Battery Pack Failure
02:10 Operating Mode Changed to Cool Max 
02:14 Defrost Terminated Due to Normal Operation 
02:15 Operating Mode Changed to Cool Reduced 
02:16 Operating Mode Changed to Cool Max 
03:00 Controller Alarms: 53-Battery Pack Failure
04:00 Controller Alarms: 53-Battery Pack Failure
________________________________________________________
Aug 02, 2026
Setpoint:-25.00, O2:OFF, CO2:OFF, Container: RPTU2500330, Serial: 04321264

Time   SupAir  RetAir 
01:00  30.00   -5.00  
02:00  30.00   -6.00  
03:00  30.00   -5.00  
Time  Event Data
00:00 Controller Alarms: 53-Battery Pack Failure
00:00 Compressor & Unit Operating Hours - Activated at Midnight
      Compressor Hours = 43910, Operating Hours = 44040
01:00 Controller Alarms: 52-Alarm List Full,
        53-Battery Pack Failure
01:30 Defrost Initiated By Timer 
01:30 Operating Mode Changed to Defrost 
02:00 Controller Alarms: 53-Battery Pack Failure
02:05 Defrost Terminated Due to Normal Operation 
02:06 Operating Mode Changed to Cool Reduced 
02:10 Operating Mode Changed to Cool Max 
03:00 Controller Alarms: 53-Battery Pack Failure
________________________________________________________
Aug 03, 2026
Setpoint:-25.00, O2:OFF, CO2:OFF, Container: RPTU2500330, Serial: 04321264

Time   SupAir  RetAir 
01:00  30.00   -8.00  
02:00  30.00   -9.00  
03:00  30.00  -10.00  
Time  Event Data
00:00 Controller Alarms: 53-Battery Pack Failure,
        60-Def Temp Sensor Failure
00:00 Compressor & Unit Operating Hours - Activated at Midnight
      Compressor Hours = 43930, Operating Hours = 44060
01:00 DataCorder Alarms: 70-Recorder Supply Temp OOR
01:05 Manual Pre-Trip Initiated By Keypad 
01:06 Operating Mode Changed to Pretrip 
01:07 P1-0 Heaters On Test: Passed- A: 5.17, B: 5.19, C: 5.17
      P1-1 Heaters Off Test: Passed- A: 5.19, B: 5.18, C: 5.19
01:07 Pre-Trip Test Termination
      P0-0: Present 
      P1-0: Passed P1-1: Passed P1-2: Not Run 
      P10-0: Not Run P10-1: Not Run P10-2: Not Run 
      
01:10 Defrost Initiated By Timer 
01:10 Operating Mode Changed to Defrost 
02:00 Controller Alarms: 53-Battery Pack Failure
02:15 Defrost Terminated Due to Normal Operation 
02:20 P5 Probe Test: P5-0: Failed , P5-1: Failed , P5-2: Passed
      STS: -12.50, RTS: -4.43, SRS: 49.41, RRS: -4.55
      P5-3 Evap Fan Dir Test: Not Run 
02:21 Operating Mode Changed to Cool Reduced 
03:00 Controller Alarms: 53-Battery Pack Failure
________________________________________________________
Aug 04, 2026
Setpoint:-25.00, O2:OFF, CO2:OFF, Container: RPTU2500330, Serial: 04321264

Time   SupAir  RetAir 
01:00  30.00  -12.00  
02:00  30.00  -13.00  
Time  Event Data
00:00 Controller Alarms: 53-Battery Pack Failure
00:00 Compressor & Unit Operating Hours - Activated at Midnight
      Compressor Hours = 43950, Operating Hours = 44080
01:00 Controller Alarms: 53-Battery Pack Failure
02:00 Controller Alarms: 53-Battery Pack Failure
________________________________________________________"""


# =============================================================================
# FUNGSI UTILITAS & DETEKSI LOG
# =============================================================================
def shift_date_string(date_str: str, days: int) -> str:
    """Menggeser string tanggal format 'Aug 01, 2026' sebesar N hari."""
    try:
        dt = datetime.strptime(date_str, "%b %d, %Y")
        return (dt + timedelta(days=int(days))).strftime("%b %d, %Y")
    except ValueError:
        return date_str


def parse_int_or_none(val) -> int | None:
    """Mengonversi nilai sel tabel menjadi integer jika valid, selain itu None."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def analyze_log(raw_text: str) -> dict:
    """Mendeteksi tanggal unik, nomor kontainer, nomor serial, dan jam mesin awal."""
    lines = raw_text.splitlines()
    unique_dates = []
    seen = set()
    for line in lines:
        m = DATE_LINE_REGEX.match(line.strip())
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            unique_dates.append(m.group(1))

    m_cont = re.search(
        r"(?:Container:|Sensor and Event Report For)\s*([A-Z0-9]+)",
        raw_text,
        re.IGNORECASE,
    )
    m_ser = re.search(
        r"(?:Controller Serial #:|Serial:)\s*([A-Z0-9]+)",
        raw_text,
        re.IGNORECASE,
    )
    m_hours = re.search(
        r"Compressor Hours\s*=\s*(\d+),\s*Operating Hours\s*=\s*(\d+)",
        raw_text,
    )

    return {
        "line_count": len(lines),
        "dates": unique_dates,
        "container": m_cont.group(1) if m_cont else "",
        "serial": m_ser.group(1) if m_ser else "",
        "comp_hours": int(m_hours.group(1)) if m_hours else 40000,
        "oper_hours": int(m_hours.group(2)) if m_hours else 40100,
        "has_hours": bool(m_hours),
    }


def init_date_rules_df(dates: list[str]) -> pd.DataFrame:
    """Membuat DataFrame default untuk tabel aturan per tanggal."""
    return pd.DataFrame(
        {
            "Tanggal Asli": dates,
            "Mode Alarm": ["Biarkan Asli"] * len(dates),
            "Ubah Suhu": [False] * len(dates),
            "Selisih SupAir": [-7.0] * len(dates),
            "Geser RetAir": [0.0] * len(dates),
            "Teks Custom": ["15-Loss Cooling"] * len(dates),
            "Custom Comp. Hrs": [""] * len(dates),
            "Custom Oper. Hrs": [""] * len(dates),
        }
    )


def init_time_rules_df() -> pd.DataFrame:
    """Membuat DataFrame kosong untuk tabel aturan khusus jam (Override)."""
    return pd.DataFrame(
        columns=[
            "Tanggal Asli",
            "Mulai (HH:MM)",
            "Selesai (HH:MM)",
            "Mode Alarm Khusus",
            "Teks Custom",
            "Mode RetAir",
            "Nilai RetAir",
            "Aturan Suhu Khusus",
            "Selisih Suhu",
        ]
    )


def init_replace_rules_df() -> pd.DataFrame:
    """Membuat DataFrame kosong untuk fitur Find & Replace All (seperti Ctrl+H)."""
    return pd.DataFrame(
        columns=[
            "Cari Teks (Find)",
            "Ganti Dengan (Replace)",
        ]
    )


def find_matching_time_rule(
    time_rules: list[dict], date_str: str | None, time_str: str | None
) -> dict | None:
    """
    Mencari aturan jam khusus yang cocok dengan tanggal dan jam (HH:MM).
    Dicari dari baris paling bawah agar aturan terbaru memiliki prioritas tertinggi.
    """
    if not date_str or not time_str or not time_rules:
        return None
    for rule in reversed(time_rules):
        r_date = str(rule.get("Tanggal Asli") or "").strip()
        r_start = str(rule.get("Mulai (HH:MM)") or "00:00").strip()
        r_end = str(rule.get("Selesai (HH:MM)") or "23:59").strip()
        if r_date == date_str and r_start <= time_str <= r_end:
            return rule
    return None


# =============================================================================
# ENGINE PEMROSESAN LOG (BACKEND CORE)
# =============================================================================
def process_log_backend(
    raw_text: str,
    meta: dict,
    new_container: str,
    new_serial: str,
    shift_days: int,
    clean_defrost: bool,
    remove_pretrip: bool,
    add_high_speed_evaps: bool,
    add_alarm_shutdown: bool,
    reset_hours: bool,
    comp_start: int,
    oper_start: int,
    df_date_rules: pd.DataFrame,
    df_time_rules: pd.DataFrame,
    df_replace_rules: pd.DataFrame | None = None,
) -> dict:
    """Menjalankan seluruh pipeline pemrosesan log DataLine."""
    text = raw_text

    # 1. Ganti SEMUA Nomor Kontainer & Serial secara global (judul maupun isi)
    old_cont = meta["container"]
    if new_container:
        if old_cont and old_cont != new_container:
            text = text.replace(old_cont, new_container)
        text = re.sub(
            r"(Sensor and Event Report For\s+)[A-Z0-9]+",
            rf"\g<1>{new_container}",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"(Container:\s*)[A-Z0-9]+",
            rf"\g<1>{new_container}",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"(Container ID Changed to\s+)[A-Z0-9]+",
            rf"\g<1>{new_container}",
            text,
            flags=re.IGNORECASE,
        )

    old_ser = meta["serial"]
    if new_serial:
        if old_ser and old_ser != new_serial:
            text = text.replace(old_ser, new_serial)
        text = re.sub(
            r"(Controller Serial #:\s*)[A-Z0-9]+",
            rf"\g<1>{new_serial}",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"(Serial:\s*)[A-Z0-9]+",
            rf"\g<1>{new_serial}",
            text,
            flags=re.IGNORECASE,
        )

    # Konversi tabel aturan ke dict/list agar akses cepat
    date_rules_map = {}
    if not df_date_rules.empty:
        for _, row in df_date_rules.iterrows():
            date_rules_map[row["Tanggal Asli"]] = row.to_dict()

    time_rules_list = []
    if not df_time_rules.empty:
        for _, row in df_time_rules.iterrows():
            if pd.notna(row.get("Tanggal Asli")) and str(row.get("Tanggal Asli")).strip():
                time_rules_list.append(row.to_dict())

    lines = text.splitlines()
    initial_line_count = len(lines)

    active_date = None
    last_mode = "Cool Max"  # Default awal agar yang pertama keluar adalah Cool Reduced
    in_defrost = False
    skip_indented = False

    comp_curr = int(comp_start)
    oper_curr = int(oper_start)
    first_hours_seen = False

    stat_alarms_handled = 0
    stat_pretrip_removed = 0
    stat_power_on_added = 0
    stat_shutdown_added = 0
    output_lines = []

    def next_alternating_mode() -> str:
        nonlocal last_mode
        if last_mode == "Cool Max":
            last_mode = "Cool Reduced"
            return "Operating Mode Changed to Cool Reduced "
        last_mode = "Cool Max"
        return "Operating Mode Changed to Cool Max "

    for idx, line in enumerate(lines):
        # Deteksi pergantian blok tanggal
        m_date = DATE_LINE_REGEX.match(line.strip())
        if m_date:
            active_date = m_date.group(1)
            skip_indented = False
            output_lines.append(line)
            continue

        # Lewati baris lanjutan (indentasi spasi / baris kosong) dari blok yang dihapus
        if skip_indented:
            if line.startswith("______"):
                skip_indented = False
            elif (len(line) > 0 and line[0].isspace()) or line.strip() == "":
                continue
            else:
                skip_indented = False

        # Hapus Manual Pre-Trip, Pre-Trip Test & Probe Test beserta rinciannya
        if remove_pretrip and POLA_PRETRIP_PROBE.match(line):
            skip_indented = True
            stat_pretrip_removed += 1
            continue

        # Tambahkan 'Operating Mode Changed to High Speed Evaps' setelah Power On (Battery Not Present)
        if add_high_speed_evaps:
            m_po = POLA_POWER_ON.match(line)
            if m_po:
                output_lines.append(line)
                next_line = lines[idx + 1] if idx + 1 < len(lines) else ""
                expected_line = f"{m_po.group(1)}Operating Mode Changed to High Speed Evaps"
                if expected_line.lower() not in next_line.lower():
                    output_lines.append(expected_line)
                    stat_power_on_added += 1
                continue

        # Update Compressor & Operating Hours (Global Auto + Custom Per Tanggal)
        m_h = POLA_HOURS.match(line)
        if m_h:
            day_rule = date_rules_map.get(active_date)
            custom_comp = parse_int_or_none(day_rule.get("Custom Comp. Hrs")) if day_rule else None
            custom_oper = parse_int_or_none(day_rule.get("Custom Oper. Hrs")) if day_rule else None

            if reset_hours or custom_comp is not None or custom_oper is not None:
                if not first_hours_seen and not reset_hours:
                    comp_curr = int(m_h.group(2))
                    oper_curr = int(m_h.group(4))
                elif first_hours_seen and reset_hours:
                    oper_inc = random.choice([20, 20, 30])
                    comp_inc = random.choice([10, 20, 20])
                    oper_curr += oper_inc
                    comp_curr += min(comp_inc, oper_inc)
                elif not reset_hours:
                    comp_curr = int(m_h.group(2))
                    oper_curr = int(m_h.group(4))

                if custom_comp is not None:
                    comp_curr = custom_comp
                if custom_oper is not None:
                    oper_curr = custom_oper

                first_hours_seen = True
                output_lines.append(
                    f"{m_h.group(1)}{comp_curr}{m_h.group(3)}{oper_curr}{m_h.group(5)}"
                )
                continue

        # Cek jam pada baris untuk Override Aturan Jam Khusus
        m_time = re.match(r"^(\d{2}:\d{2})\b", line)
        line_time = m_time.group(1) if m_time else None

        day_rule = date_rules_map.get(active_date)
        time_rule = find_matching_time_rule(time_rules_list, active_date, line_time)

        # Resolve Mode Alarm efektif (Aturan Jam Khusus menimpa Aturan Tanggal)
        alarm_mode = day_rule["Mode Alarm"] if day_rule else "Biarkan Asli"
        custom_alarm_text = str(day_rule.get("Teks Custom") or "15-Loss Cooling") if day_rule else "15-Loss Cooling"

        if time_rule:
            tr_alarm = str(time_rule.get("Mode Alarm Khusus") or "Ikuti Aturan Tanggal")
            if tr_alarm != "Ikuti Aturan Tanggal":
                alarm_mode = tr_alarm
                if alarm_mode == "Ganti 53 -> Custom":
                    custom_alarm_text = str(time_rule.get("Teks Custom") or "15-Loss Cooling")

        is_alarm_15 = alarm_mode == "Alarm 15 (Loss Cooling)"

        # Aturan Suhu (RetAir & SupAir otomatis mengikuti)
        m_suhu = POLA_SUHU.match(line)
        if m_suhu:
            jam = m_suhu.group(1)
            old_sup = float(m_suhu.group(2))
            old_ret = float(m_suhu.group(3))

            # a) Hitung RetAir baru (Override Jam menimpa Geser RetAir per Tanggal)
            new_ret = old_ret
            ret_changed = False

            tr_ret_mode = (
                str(time_rule.get("Mode RetAir") or "Ikuti Aturan Tanggal")
                if time_rule
                else "Ikuti Aturan Tanggal"
            )
            if time_rule and tr_ret_mode != "Ikuti Aturan Tanggal":
                val_ret = time_rule.get("Nilai RetAir")
                val_ret_f = float(val_ret) if pd.notna(val_ret) else 0.0
                if tr_ret_mode == "Set Nilai Tetap":
                    new_ret = val_ret_f
                    ret_changed = True
                elif tr_ret_mode == "Geser (+/-)" and val_ret_f != 0.0:
                    new_ret = old_ret + val_ret_f
                    ret_changed = True
            elif day_rule:
                val_day_ret = day_rule.get("Geser RetAir")
                val_day_ret_f = float(val_day_ret) if pd.notna(val_day_ret) else 0.0
                if val_day_ret_f != 0.0:
                    new_ret = old_ret + val_day_ret_f
                    ret_changed = True

            # b) Hitung SupAir baru berdasarkan new_ret
            eff_temp_mode = "Biarkan Asli"
            eff_temp_diff = 0.0

            tr_temp = (
                str(time_rule.get("Aturan Suhu Khusus") or "Ikuti Aturan Tanggal")
                if time_rule
                else "Ikuti Aturan Tanggal"
            )
            if time_rule and tr_temp != "Ikuti Aturan Tanggal":
                eff_temp_mode = tr_temp
                val_diff = time_rule.get("Selisih Suhu")
                eff_temp_diff = float(val_diff) if pd.notna(val_diff) else 0.0
            elif is_alarm_15:
                eff_temp_mode = "Otomatis Alarm 15 (-1/-2)"
            elif day_rule and bool(day_rule.get("Ubah Suhu")):
                eff_temp_mode = "Selisih Manual"
                val_diff = day_rule.get("Selisih SupAir")
                eff_temp_diff = float(val_diff) if pd.notna(val_diff) else 0.0

            if eff_temp_mode == "Otomatis Alarm 15 (-1/-2)":
                diff = random.choice([-1.0, -2.0])
                sup_baru = new_ret + diff
                output_lines.append(f"{jam} {sup_baru:6.2f}  {new_ret:6.2f}  ")
                continue
            elif eff_temp_mode == "Selisih Manual":
                sup_baru = new_ret + eff_temp_diff
                output_lines.append(f"{jam} {sup_baru:6.2f}  {new_ret:6.2f}  ")
                continue
            elif ret_changed:
                # Jika SupAir tidak diatur manual, otomatis ikut bergeser mempertahankan selisih aslinya
                sup_baru = old_sup + (new_ret - old_ret)
                output_lines.append(f"{jam} {sup_baru:6.2f}  {new_ret:6.2f}  ")
                continue

        # Deteksi Defrost Initiated
        if "Defrost Initiated" in line:
            if is_alarm_15:
                m_di = POLA_DEFROST_INIT.match(line)
                if m_di:
                    line = f"{m_di.group(1)}Defrost Initiated Due to Loss of Cool"
            output_lines.append(line)
            continue

        # Deteksi mulai & selesai Defrost
        if "Operating Mode Changed to Defrost" in line:
            in_defrost = True
            output_lines.append(line)
            continue
        if "Defrost Terminated" in line:
            in_defrost = False
            output_lines.append(line)
            continue

        # Aturan DI DALAM BLOK DEFROST
        if clean_defrost and in_defrost:
            if (
                "Operating Mode Changed to Cool Max" in line
                or "Operating Mode Changed to Cool Reduced" in line
            ):
                continue

            m_al_def = POLA_ALARM.match(line)
            if m_al_def:
                jam = m_al_def.group(1)
                isi = m_al_def.group(2).strip()
                if is_alarm_15:
                    output_lines.append(f"{jam} Controller Alarms: 15-Loss Cooling")
                    if isi.endswith(","):
                        skip_indented = True
                    stat_alarms_handled += 1
                    continue
                elif "15-" in isi:
                    output_lines.append(line)
                    continue
                else:
                    if isi.endswith(","):
                        skip_indented = True
                    stat_alarms_handled += 1
                    continue

        # Catat state Cool Reduced / Cool Max di luar Defrost
        if "Operating Mode Changed to Cool Reduced" in line:
            last_mode = "Cool Reduced"
            output_lines.append(line)
            continue
        if "Operating Mode Changed to Cool Max" in line:
            last_mode = "Cool Max"
            output_lines.append(line)
            continue

        # Aturan Alarm DI LUAR DEFROST
        m_alarm = POLA_ALARM.match(line)
        if m_alarm and (day_rule or time_rule):
            jam = m_alarm.group(1)
            isi = m_alarm.group(2).strip()

            if is_alarm_15:
                output_lines.append(line.replace("53-Battery Pack Failure", "15-Loss Cooling"))
                stat_alarms_handled += 1
                continue
            elif alarm_mode == "Ganti 53 -> Custom":
                new_line = line.replace(
                    "53-Battery Pack Failure",
                    custom_alarm_text.strip() or "15-Loss Cooling",
                )
                output_lines.append(new_line)
                if add_alarm_shutdown and new_line != line:
                    next_line = lines[idx + 1] if idx + 1 < len(lines) else ""
                    expected_shutdown = f"{jam} Operating Mode Changed to Alarm Shutdown"
                    if expected_shutdown.lower() not in next_line.lower():
                        output_lines.append(expected_shutdown)
                        stat_shutdown_added += 1
                stat_alarms_handled += 1
                continue
            elif alarm_mode == "Selang-seling (Semua Alarm)":
                output_lines.append(f"{jam} {next_alternating_mode()}")
                if isi.endswith(","):
                    skip_indented = True
                stat_alarms_handled += 1
                continue
            elif alarm_mode == "Selang-seling (53 saja)":
                if isi == "53-Battery Pack Failure":
                    output_lines.append(f"{jam} {next_alternating_mode()}")
                    stat_alarms_handled += 1
                    continue
                elif "53-Battery Pack Failure" in isi:
                    cleaned = line.replace("53-Battery Pack Failure,", "").replace(
                        "53-Battery Pack Failure", ""
                    )
                    output_lines.append(cleaned)
                    stat_alarms_handled += 1
                    continue

        # Bersihkan baris lanjutan alarm 53 jika mode Selang-seling (53 saja)
        if (
            alarm_mode == "Selang-seling (53 saja)"
            and "53-Battery Pack Failure" in line
            and len(line) > 0
            and line[0].isspace()
        ):
            stat_alarms_handled += 1
            continue

        output_lines.append(line)

    final_text = "\n".join(output_lines)

    # Geser semua tanggal di tahap paling akhir
    if shift_days != 0:
        final_text = DATE_REGEX_GLOBAL.sub(
            lambda m: shift_date_string(m.group(0), shift_days), final_text
        )

    # Terapkan Find & Replace All (seperti Ctrl+H)
    if df_replace_rules is not None and not df_replace_rules.empty:
        for _, row in df_replace_rules.iterrows():
            raw_find = row.get("Cari Teks (Find)")
            raw_repl = row.get("Ganti Dengan (Replace)")
            if pd.notna(raw_find):
                find_txt = str(raw_find)
                repl_txt = "" if pd.isna(raw_repl) else str(raw_repl)
                if find_txt:
                    final_text = final_text.replace(find_txt, repl_txt)

    date_range_str = "-"
    if meta["dates"]:
        d_start = shift_date_string(meta["dates"][0], shift_days)
        d_end = shift_date_string(meta["dates"][-1], shift_days)
        date_range_str = f"{d_start} s/d {d_end}"

    return {
        "final_text": final_text,
        "initial_lines": initial_line_count,
        "final_lines": len(output_lines),
        "alarms_handled": stat_alarms_handled,
        "pretrip_removed": stat_pretrip_removed,
        "power_on_added": stat_power_on_added,
        "shutdown_added": stat_shutdown_added,
        "date_range": date_range_str,
        "final_container": new_container or old_cont or "-",
        "final_serial": new_serial or old_ser or "-",
    }


# =============================================================================
# INISIALISASI SESSION STATE
# =============================================================================
if "raw_text" not in st.session_state:
    st.session_state.raw_text = ""
if "last_signature" not in st.session_state:
    st.session_state.last_signature = ""
if "date_rules_df" not in st.session_state:
    st.session_state.date_rules_df = init_date_rules_df([])
if "time_rules_df" not in st.session_state:
    st.session_state.time_rules_df = init_time_rules_df()
if "replace_rules_df" not in st.session_state:
    st.session_state.replace_rules_df = init_replace_rules_df()
if "processed_result" not in st.session_state:
    st.session_state.processed_result = None


def sync_state_with_raw_text(text: str):
    """Memperbarui tabel aturan saat teks log berubah."""
    sig = f"{len(text)}:{hash(text)}"
    if sig != st.session_state.last_signature:
        st.session_state.last_signature = sig
        meta = analyze_log(text)
        st.session_state.date_rules_df = init_date_rules_df(meta["dates"])
        st.session_state.time_rules_df = init_time_rules_df()
        st.session_state.replace_rules_df = init_replace_rules_df()
        st.session_state.processed_result = None


# =============================================================================
# ANTARMUKA STREAMLIT (UI)
# =============================================================================
head_col1, head_col2 = st.columns([3, 1])
with head_col1:
    st.title("❄️ Reefer DataLine Log Editor")
    st.caption("Editor log kontainer reefer (.txt) fleksibel berbasis Python & Streamlit — 100% lokal.")
with head_col2:
    st.write("")
    btn_c1, btn_c2 = st.columns(2)
    with btn_c1:
        if st.button("Muat Contoh", use_container_width=True):
            st.session_state.raw_text = SAMPLE_LOG
            sync_state_with_raw_text(SAMPLE_LOG)
            st.rerun()
    with btn_c2:
        if st.button("Reset", use_container_width=True):
            st.session_state.raw_text = ""
            sync_state_with_raw_text("")
            st.rerun()

st.divider()

# -----------------------------------------------------------------------------
# LANGKAH 1 & 2: INPUT DATA & PENGATURAN UMUM
# -----------------------------------------------------------------------------
col_left, col_right = st.columns([7, 5], gap="large")

with col_left:
    st.subheader("1. Input File Log (.txt)")
    uploaded_file = st.file_uploader("Upload file log DataLine (.txt)", type=["txt"])
    if uploaded_file is not None:
        uploaded_str = uploaded_file.getvalue().decode("utf-8", errors="ignore")
        if uploaded_str != st.session_state.raw_text:
            st.session_state.raw_text = uploaded_str
            sync_state_with_raw_text(uploaded_str)

    pasted_text = st.text_area(
        "Atau tempel (paste) isi log DataLine di sini:",
        value=st.session_state.raw_text,
        height=180,
        placeholder="Tempel teks log DataLine di sini...",
    )
    if pasted_text != st.session_state.raw_text:
        st.session_state.raw_text = pasted_text
        sync_state_with_raw_text(pasted_text)

    meta = analyze_log(st.session_state.raw_text)

    if st.session_state.raw_text.strip():
        st.info(
            f"**Terdeteksi:** Kontainer `{meta['container'] or '-'}` | "
            f"Serial `{meta['serial'] or '-'}` | "
            f"**{len(meta['dates'])} hari** ({meta['dates'][0] if meta['dates'] else '-'} s/d {meta['dates'][-1] if meta['dates'] else '-'}) | "
            f"Jam Mesin Awal: `Comp {meta['comp_hours']}, Oper {meta['oper_hours']}`"
        )

with col_right:
    st.subheader("2. Pengaturan Umum (Global)")
    g1, g2, g3 = st.columns(3)
    with g1:
        new_container = st.text_input("Nomor Kontainer Baru", value=meta["container"])
    with g2:
        new_serial = st.text_input("Nomor Serial Baru", value=meta["serial"])
    with g3:
        shift_days = st.number_input("Geser Tanggal (Hari)", value=0, step=1, help="+ maju, - mundur, 0 tetap")

    clean_defrost = st.checkbox(
        "Bersihkan blok Defrost (hapus semua alarm kecuali 15, Cool Max & Cool Reduced)",
        value=True,
    )
    remove_pretrip = st.checkbox(
        "Hapus Manual Pre-Trip, Pre-Trip Test & Probe Test (blok penuh P0-0 s/d P10-0)",
        value=True,
    )
    add_high_speed_evaps = st.checkbox(
        "Tambahkan 'Operating Mode Changed to High Speed Evaps' setelah 'Power On (Battery Not Present)'",
        value=True,
    )
    add_alarm_shutdown = st.checkbox(
        "Tambahkan 'Operating Mode Changed to Alarm Shutdown' setelah Alarm Custom (Ganti 53 -> Custom)",
        value=True,
    )
    reset_hours = st.checkbox(
        "Atur Ulang Compressor & Operating Hours (naik otomatis kelipatan 10 tiap 00:00)",
        value=False,
    )

    h1, h2 = st.columns(2)
    with h1:
        comp_start = st.number_input(
            "Compressor Hours Awal", value=meta["comp_hours"], step=10, disabled=not reset_hours
        )
    with h2:
        oper_start = st.number_input(
            "Operating Hours Awal", value=meta["oper_hours"], step=10, disabled=not reset_hours
        )

st.divider()

# -----------------------------------------------------------------------------
# LANGKAH 3: ATURAN INTERAKTIF PER TANGGAL + AKSI CEPAT
# -----------------------------------------------------------------------------
st.subheader("3. Aturan Interaktif Per Tanggal")

if not meta["dates"]:
    st.warning("Upload file `.txt`, paste teks log, atau klik **Muat Contoh** di kanan atas untuk menampilkan daftar tanggal.")
else:
    # Aksi Cepat: Terapkan Rentang Tanggal & Semua Tanggal
    with st.expander("⚡ Aksi Cepat: Terapkan ke Rentang Tanggal / Semua Tanggal", expanded=True):
        q_c1, q_c2 = st.columns(2)
        with q_c1:
            if st.button("Set Semua: Selang-seling (Semua Alarm)", use_container_width=True):
                st.session_state.date_rules_df["Mode Alarm"] = "Selang-seling (Semua Alarm)"
                st.rerun()
        with q_c2:
            if st.button("Set Semua: Biarkan Asli", use_container_width=True):
                st.session_state.date_rules_df["Mode Alarm"] = "Biarkan Asli"
                st.session_state.date_rules_df["Ubah Suhu"] = False
                st.rerun()

        b1, b2, b3, b4, b5, b6 = st.columns([1.4, 1.4, 1.8, 1.4, 1.2, 1.2])
        with b1:
            bulk_start = st.selectbox("Tanggal Mulai", meta["dates"], index=0)
        with b2:
            bulk_end = st.selectbox("Tanggal Selesai", meta["dates"], index=len(meta["dates"]) - 1)
        with b3:
            bulk_mode = st.selectbox("Mode Alarm (Rentang)", ALARM_MODES, index=1)
        with b4:
            bulk_custom = st.text_input("Teks Custom", value="15-Loss Cooling")
        with b5:
            bulk_temp_chk = st.checkbox("Ubah Suhu?", value=False)
            bulk_temp_diff = st.number_input("Selisih", value=-7.0, step=0.5, disabled=not bulk_temp_chk)
        with b6:
            st.write("")
            st.write("")
            if st.button("Terapkan Rentang", type="secondary", use_container_width=True):
                idx_s = meta["dates"].index(bulk_start)
                idx_e = meta["dates"].index(bulk_end)
                lo, hi = min(idx_s, idx_e), max(idx_s, idx_e)
                mask = st.session_state.date_rules_df["Tanggal Asli"].isin(meta["dates"][lo : hi + 1])
                st.session_state.date_rules_df.loc[mask, "Mode Alarm"] = bulk_mode
                st.session_state.date_rules_df.loc[mask, "Teks Custom"] = bulk_custom
                st.session_state.date_rules_df.loc[mask, "Ubah Suhu"] = bulk_temp_chk
                if bulk_temp_chk:
                    st.session_state.date_rules_df.loc[mask, "Selisih SupAir"] = bulk_temp_diff
                st.rerun()

    # Tabel Editor Per Tanggal
    edited_date_df = st.data_editor(
        st.session_state.date_rules_df,
        use_container_width=True,
        hide_index=True,
        key="editor_date_rules",
        column_config={
            "Tanggal Asli": st.column_config.TextColumn(disabled=True),
            "Mode Alarm": st.column_config.SelectboxColumn("Mode Alarm", options=ALARM_MODES, required=True),
            "Ubah Suhu": st.column_config.CheckboxColumn("Ubah SupAir?"),
            "Selisih SupAir": st.column_config.NumberColumn("Selisih SupAir", format="%.2f", step=0.5),
            "Geser RetAir": st.column_config.NumberColumn(
                "Geser RetAir (+/-)",
                format="%.2f",
                step=0.5,
                help="Contoh: -1.00 mengubah RetAir -4 jadi -5 dan SupAir ikut otomatis",
            ),
            "Teks Custom": st.column_config.TextColumn("Teks Custom (Jika Custom)"),
            "Custom Comp. Hrs": st.column_config.TextColumn("Custom Comp. Hrs (Kosong = Auto)"),
            "Custom Oper. Hrs": st.column_config.TextColumn("Custom Oper. Hrs (Kosong = Auto)"),
        },
    )
    st.session_state.date_rules_df = edited_date_df

    st.divider()

    # -------------------------------------------------------------------------
    # LANGKAH 4: ATURAN KHUSUS BEBAS TANGGAL & JAM (OVERRIDE)
    # -------------------------------------------------------------------------
    st.subheader("4. Aturan Khusus Bebas Tanggal & Jam (Override)")
    st.caption(
        "Tambahkan baris baru di tabel bawah untuk menimpa aturan harian pada tanggal & rentang jam (`HH:MM`) tertentu. "
        "Anda juga bisa mengubah **RetAir** di jam tertentu (`Set Nilai Tetap` misal `-5.00` atau `Geser (+/-)`), maka **SupAir** otomatis mengikuti selisihnya."
    )

    edited_time_df = st.data_editor(
        st.session_state.time_rules_df,
        use_container_width=True,
        num_rows="dynamic",
        key="editor_time_rules",
        column_config={
            "Tanggal Asli": st.column_config.SelectboxColumn("Tanggal Asli", options=meta["dates"], required=True),
            "Mulai (HH:MM)": st.column_config.TextColumn("Mulai (HH:MM)", default="00:00", help="Format 24 jam, misal 14:00"),
            "Selesai (HH:MM)": st.column_config.TextColumn("Selesai (HH:MM)", default="23:59", help="Format 24 jam, misal 23:59"),
            "Mode Alarm Khusus": st.column_config.SelectboxColumn(
                "Mode Alarm Khusus", options=TIME_ALARM_MODES, default="Ikuti Aturan Tanggal"
            ),
            "Teks Custom": st.column_config.TextColumn("Teks Custom", default="15-Loss Cooling"),
            "Mode RetAir": st.column_config.SelectboxColumn(
                "Mode RetAir", options=TIME_RETAIR_MODES, default="Ikuti Aturan Tanggal"
            ),
            "Nilai RetAir": st.column_config.NumberColumn(
                "Nilai RetAir", default=-5.0, format="%.2f", step=0.5, help="Nilai tetap atau besar pergeseran RetAir"
            ),
            "Aturan Suhu Khusus": st.column_config.SelectboxColumn(
                "Aturan SupAir Khusus", options=TIME_TEMP_MODES, default="Ikuti Aturan Tanggal"
            ),
            "Selisih Suhu": st.column_config.NumberColumn("Selisih SupAir", default=-7.0, format="%.2f", step=0.5),
        },
    )
    st.session_state.time_rules_df = edited_time_df

    st.divider()

    # -------------------------------------------------------------------------
    # LANGKAH 5: FIND & REPLACE ALL (SEPERTI CTRL+H)
    # -------------------------------------------------------------------------
    st.subheader("5. Find & Replace All (Seperti Ctrl+H)")
    st.caption(
        "Ganti teks apa saja secara massal di seluruh file hasil. Bisa tambah banyak baris sekaligus (kosongkan kolom Ganti Dengan jika ingin menghapus teks)."
    )

    edited_replace_df = st.data_editor(
        st.session_state.replace_rules_df,
        use_container_width=True,
        num_rows="dynamic",
        key="editor_replace_rules",
        column_config={
            "Cari Teks (Find)": st.column_config.TextColumn(
                "Cari Teks (Find)", help="Teks lama yang ingin diganti di seluruh file"
            ),
            "Ganti Dengan (Replace)": st.column_config.TextColumn(
                "Ganti Dengan (Replace)", help="Teks pengganti (biarkan kosong untuk menghapus)"
            ),
        },
    )
    st.session_state.replace_rules_df = edited_replace_df

    st.divider()

    # -------------------------------------------------------------------------
    # LANGKAH 6: PROSES & EXPORT HASIL
    # -------------------------------------------------------------------------
    if st.button("⚡ Proses Log Sekarang", type="primary", use_container_width=True):
        try:
            st.session_state.processed_result = process_log_backend(
                raw_text=st.session_state.raw_text,
                meta=meta,
                new_container=new_container.strip(),
                new_serial=new_serial.strip(),
                shift_days=int(shift_days),
                clean_defrost=clean_defrost,
                remove_pretrip=remove_pretrip,
                add_high_speed_evaps=add_high_speed_evaps,
                add_alarm_shutdown=add_alarm_shutdown,
                reset_hours=reset_hours,
                comp_start=int(comp_start),
                oper_start=int(oper_start),
                df_date_rules=st.session_state.date_rules_df,
                df_time_rules=st.session_state.time_rules_df,
                df_replace_rules=st.session_state.replace_rules_df,
            )
            st.success("Log berhasil diproses!")
        except Exception as exc:
            st.error(f"Terjadi kesalahan saat memproses log: {exc}")

    # Tampilkan Output jika sudah diproses
    res = st.session_state.processed_result
    if res is not None:
        st.subheader("6. Hasil Pemrosesan & Export")

        # Ringkasan Statistik
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Baris Awal -> Akhir", f"{res['initial_lines']} -> {res['final_lines']}")
        m2.metric("Alarm Ditangani", res["alarms_handled"])
        m3.metric("Pre-Trip / Probe Dihapus", res["pretrip_removed"])
        m4.metric("Kontainer / Serial", f"{res['final_container']} / {res['final_serial']}")

        st.caption(
            f"Rentang Tanggal Hasil: **{res['date_range']}** | "
            f"High Speed Evaps ditambahkan: **{res['power_on_added']}** | "
            f"Alarm Shutdown ditambahkan: **{res['shutdown_added']}**"
        )

        # Tombol Download (.txt)
        nama_file = f"Edited_{res['final_container']}.txt" if res["final_container"] != "-" else "Edited_Reefer_Log.txt"
        st.download_button(
            label="📥 Download Hasil Log (.txt)",
            data=res["final_text"].encode("utf-8"),
            file_name=nama_file,
            mime="text/plain",
            type="primary",
            use_container_width=True,
        )

        # Preview Hasil Log
        st.text_area(
            "Preview Hasil Log:",
            value=res["final_text"],
            height=400,
        )
