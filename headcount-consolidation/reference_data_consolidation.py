# ============================================================
# REFERENCE DATA / HEADCOUNT / APPIAN CONSOLIDATION
# FULL CONSOLIDATED SCRIPT
#
# Fixes in this version:
#   1. FRC reconciliation now uses ALL Appian rows (previously rows
#      without a Position ID were dropped before the reconciliation).
#   2. apply_data_types only strips a trailing ".0" and only converts
#      a column to numbers/dates when no value would be lost.
#   3. Rows with a blank Position Number are kept (previously all but
#      one were silently dropped by drop_duplicates).
#   4. FRC reconciliation no longer uppercases FRC Code in the
#      exported Reference file.
#   5. Pre/Post comparison is text-based, so 1234 vs "1234" is not
#      reported as a change.
#   6. HIRING_FLG can optionally be reset each run (RESET_HIRING_FLG).
#   7. Removed positions can optionally be dropped from the Reference
#      output (DROP_REMOVED_POSITIONS).
#   8. ID columns are formatted as "0" instead of "#,##0".
#   9. Columns are converted to object dtype before cell-by-cell
#      updates (avoids pandas 2.x warnings / pandas 3 errors).
#  10. Job Summary exclusions can be maintained on the Config sheet.
#
# Comments_RD rules (applied in this order):
#   a. Vacant last month, occupied this month      -> "Onboarded"
#   b. STATUS_APPROVAL = AWAITING COO-BE-LEAD APPROVAL
#      or AWAITING APPROVAL FROM OPCO              -> "AWAITING FRC APPROVAL"
#   c. STATUS_APPROVAL = OPCO APPROVED and
#      Comments_RD blank                           -> "RAISE IJP"
#   d. HIRING_FLG not YES -> the default comments in
#      COMMENTS_DEFAULTS_HIRING_ONLY ("RAISE IJP", "AWAITING FRC
#      APPROVAL") are removed (they only apply to hiring positions)
#
# Input files: leave the C:\YOUR_PATH placeholders in section 1 and a
# Windows "Open" box asks for each file when the script runs.
#
# Leaver rule (applies after every other rule, no exceptions):
#   Vacant position (STATUS = VACANT or no employee) -> Leaver blank;
#   a vacant position can never have LEAVER = YES
# Fields never updated (DO_NOT_UPDATE_FIELDS in section 1, e.g. the
# LV 2027 fields): every rule leaves them exactly as they are in the
# Reference Data file (reference_file), so values already updated
# there come through unchanged.
# Vacant last month = Employee Name Vacant/blank or Status = VACANT in
# the PM file; filled = real Employee Name in HC for the SAME Position
# Number (see the "Filled-Changed check" sheet).
# Filled position rule (vacant last month and occupied this month, OR
# a different employee in the position this month):
#   Vacant last month, occupied this month         -> Committed Offer,
#   Candidate Name, Joiner flag, Joiner Month, Comments_RD and Leaver
#   blanked, Status flag set to PHYSICAL
# Vacated position rule:
#   Occupied last month, vacant this month         -> Employee Name
#   "Vacant", Status flag set to VACANT, Leaver cleared
# HC names: built from Employee First + Last Name; blank or
# "Unspecified" in HC means the position is vacant.
# Position attributes (GCB, Position Title, Work Location, ...):
#   HC "Position Global Career Band" is read as the Reference's GCB
#   column (other spellings likewise), so new positions get a GCB;
#   a BLANK in HC / Appian never wipes the value already in the
#   Reference (kept values listed on "Blank values kept").
# Appian rule (APPIAN_CONFIG sheet of the Reference Data file):
#   Each field listed is copied from the Appian extract. An Appian row
#   goes to the one position in this month's HC that carries its FRC
#   Code (APPIAN_FRC_FIRST = True in section 1), else to its Position
#   ID (blank -> New_Migrations by FRC Code, else Existing Position ID
#   for Replacement roles); still nothing -> the one position in the
#   Reference Data with that FRC Code. Two Appian rows for one position
#   -> the row with the position's own FRC Code. Replacement roles:
#   the position being replaced (Existing Position ID) is never the
#   target - when the FRC Code is on it AND one other position, the
#   Appian row goes to the other position.
#   Field names are matched ignoring case, spaces, "_" and "-"; an
#   "Appian Field" column on APPIAN_CONFIG gives the Appian name when
#   it differs. See "Appian field check", "Appian changes", "Appian not
#   matched", "Appian FRC check" and "Appian match" on "new positions
#   added in CM".
#   New positions whose FRC Code matches the Appian row: the fields in
#   APPIAN_NEW_POSITION_FIELDS (section 1 - Role Type, GCB Level,
#   Request Status, Resource Name, Exit Date, Role Movement, Sub
#   Function Head Status, COO Status, OPCO Status) are copied too, even
#   when not on APPIAN_CONFIG (a blank in Appian never wipes the value).
# Position defaults (section 9A.3) - new positions; existing positions
# only where the field is BLANK:
#   TEAM_RD = MR; MR_LEAD, Sub Team and Regional RD = the values on the
#   first record with the same Functional Manager (Functional Manager
#   Position Level Employee Name) in last month's
#   Reference (else the Functional Manager's own row); OLD_EMP_RD =
#   "NEW POSITION" (new positions). Listed on the "Position defaults" sheet.
# OPCO approved rule (section 9D.4) - STATUS_APPROVAL = OPCO APPROVED,
# only fields that are BLANK (nothing is overwritten), only the fields
# in OPCO_DEFAULT_FIELDS (now LV-2027 and JN-2027):
#   LV-2027 and JN-2027 -> YES (the only change ever made to LV 2027;
#   LV-2027 is never set on a vacant position)
#   Candidate Name / IJP Req ID / Joiner Month are NOT filled in
#   Positions filled this month are skipped. See "OPCO approved updates".
# Committed offer rule:
#   Comments_RD = OFFERED                          -> Committed Offer = YES
#   (all Committed Offer = YES positions listed on "Committed Offers")
# Sub Function Head rule:
#   Position in HC, Sub Function Head Status BLANK in PM and
#   Completed in Appian this month                 -> HIRING_FLG, LEAVER
#                                                     and JOINER = YES
#                                                     (LEAVER blank if vacant);
#   and if Status = PHYSICAL                       -> HIRING AGAINST
#                                                     PHYSICAL_RD = YES
#   "Completed" or "Approved" both count (SFH_APPROVED_VALUES).
#   HIRING_FLG = X (HIRING_FLG_IGNORE_VALUES) -> position ignored
# HIRING AGAINST PHYSICAL_RD = YES                 -> LEAVER = YES and
#                                                     JOINER = YES
#   EXCEPTION: same FRC Code on another row that is VACANT -> JOINER =
#   YES and HIRING_FLG = YES on that vacant row, LEAVER = YES on the
#   physical row
#   (HAP_SETS_LEAVER_JOINER; HIRING_FLG = X ignored)
#   SFH_RULE_VACANT_ONLY = True: VACANT positions only -
#   occupied / PHYSICAL positions are left unchanged, EXCEPT new
#   positions this month (not in last month's Reference), which are
#   flagged even if PHYSICAL (SFH_NEW_POSITIONS_EVEN_IF_PHYSICAL)
# DEMISE rule (Hyderabad) - VACANT positions only:
#   VACANT position, location like Hyderabad, Sub Function Head Status
#   = Completed now, position in HC, HIRING_FLG not already DEMISE in PM
#   (instead of the hiring outcome above)  -> HIRING_FLG = DEMISE,
#     NEW_POSITION_FLAG = DEMISE, LEAVER blank, Comments_RD = "DEMISE",
#     HIRING AGAINST PHYSICAL_RD blank. An OCCUPIED Hyderabad position
#     gets the normal hiring outcome above. Every VACANT Hyderabad
#     position is listed on the "DEMISE check" sheet with the outcome.
#   (DEMISE_ONLY_NEWLY_APPROVED = True: only where blank in the PM file)
# Hiring flag rule (HIRING_FLG and HIRING AGAINST PHYSICAL_RD):
#   Vacant last month with flag = YES, filled
#   this month                                     -> flag removed
# New position rule:
#   Position Number not in last month's Reference  -> NEW_POSITION_FLAG =
#                                                     "NEW POSITION"
#   (existing flag values are never overwritten)
#   Status flag set to PHYSICAL (employee in HC) or VACANT (no
#   employee in HC); same for an existing position whose Status flag
#   is blank in the PM file
# Weekly hiring tracker (optional, section 9I.2, runs last):
#   latest tracker row per position -> Candidate Name, Joiner Month
#   (joining date), IJP Req ID and Hiring Status in the Reference and the
#   MR Hiring Update (blank tracker values never wipe a value)
# LWD rule:
#   Current month Employee ID = Employee ID (MR_Leavers_CM)
#                                                  -> LWD = Termination Date
#   (only Employee Class = Employee; exited employees / Vacant
#    positions are not updated)
#
# Outputs (all in the OUTPUT folder): Reference, Exception Report,
# MR Hiring Update, FRC Reconciliation and Run_Log_<timestamp>.txt
# ============================================================

import os
import re
import sys

import numpy as np
import pandas as pd

from datetime import datetime, date as date_type
from openpyxl import load_workbook
from openpyxl.styles import PatternFill, Font, Alignment
from openpyxl.utils import get_column_letter


# ============================================================
# 1. INPUT FILES / OUTPUT FOLDER / OPTIONS
# ============================================================

reference_file = r"C:\YOUR_PATH\Reference_Data_Hierarchy.xlsx"
hc_file = r"C:\YOUR_PATH\HC_Current_Month.xlsx"
appian_file = r"C:\YOUR_PATH\Appian.xlsx"
# Leavers file - its Termination Date updates LWD (section 9G).
# Optional: if this file is not found, the LWD update is skipped.
leavers_file = r"C:\YOUR_PATH\MR_Leavers_CM.xlsx"
# Weekly hiring tracker - latest Candidate Name, joining date, IJP Req
# number and Hiring Status (section 9I.2, runs last). Optional: skipped if not found.
# "*" = any text, e.g. r"C:\YOUR_PATH\*MR Workforce Planning*.xlsx" -> the
# NEWEST matching file is used (the date in the name can change weekly)
tracker_file = r"C:\YOUR_PATH\*MR Workforce Planning*.xlsx"
# Outputs go to an OUTPUT folder next to this script.
# To use a different folder, replace this line with e.g.
#   output_folder = r"C:\YOUR_PATH\OUTPUT"
output_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "OUTPUT")
# Rules configuration file (optional) - its values override the settings
# in sections 1 and 2 (see "RULES CONFIGURATION FILE" below). Default:
# MR_Rules_Config.xlsx next to this script.
CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd(),
    "MR_Rules_Config.xlsx",
)

# True  -> HIRING_FLG is cleared and re-derived every run
# False -> existing YES values are kept (original behaviour)
RESET_HIRING_FLG = False

# Sub Function Head rule (9E): Sub Function Head Status BLANK in last
# month's Reference (PM) and approved in Appian this month
# -> HIRING_FLG / JOINER = YES.
# Appian Sub Function Head Status values that count as approved (any case):
SFH_APPROVED_VALUES = ["Completed", "Approved"]
# False -> the Sub Function Head rule is OFF (DEMISE still applies)
SFH_RULE_ENABLED = True
# False -> every position is flagged, vacant or occupied (occupied: LEAVER
#          = YES and, for PHYSICAL, HIRING AGAINST PHYSICAL_RD = YES)
# True  -> ONLY VACANT positions (Status = VACANT or no employee) are
#          flagged; occupied (PHYSICAL) positions are left unchanged
SFH_RULE_VACANT_ONLY = False
# HIRING_FLG values that make a position IGNORED by the hiring flag rules
# (9E: Sub Function Head rule, DEMISE, HIRING AGAINST PHYSICAL_RD /
# JOINERS = YES): HIRING_FLG stays as it is (e.g. X) and nothing else
# (LEAVER, JOINER, HIRING AGAINST ...) is changed by those rules.
# Checked in last month's Reference and the current value, any case.
HIRING_FLG_IGNORE_VALUES = ["X"]
# False -> HIRING_FLG_IGNORE_VALUES not used (X positions not ignored)
HIRING_FLG_IGNORE_ENABLED = True
# True -> HIRING AGAINST PHYSICAL_RD = YES -> LEAVER = YES and JOINER = YES
#         EXCEPTION: the same FRC Code (trailing _OLD ignored) is on
#         another row that is VACANT -> JOINER = YES and HIRING_FLG = YES
#         on that vacant row, LEAVER = YES on the physical row (JOINER
#         not set there).
#         (after the rules in 9E; HIRING_FLG = X positions ignored).
#         Changes listed on the "Leaver-Joiner set (HAP)" sheet.
HAP_SETS_LEAVER_JOINER = True
# True -> same rule also for LV-2027 (leaver) and JN-2027 (joiner) when
#         the position is NOT OPCO approved (STATUS_APPROVAL is not
#         "OPCO APPROVED" - e.g. AWAITING COO-BE-LEAD APPROVAL):
#         HIRING AGAINST PHYSICAL_RD = YES -> LV-2027 = YES, JN-2027 = YES
#         (only when BLANK - a value already there is kept, as in 9D.4);
#         same FRC on a vacant row -> LV-2027 on the physical row,
#         JN-2027 (+ HIRING_FLG = YES) on the vacant row.
#         OPCO approved positions: LV-2027 / JN-2027 from the OPCO rule (9D.4).
HAP_SETS_LV_JN_IF_NOT_OPCO = True
# True -> LV-2027 is only set to YES where HIRING_FLG = YES. A LV-2027
#         set this run (OPCO rule 9D.4 or HIRING AGAINST PHYSICAL above)
#         on a row whose HIRING_FLG is not YES (blank, NO, X, ...) is put
#         back to last month's value. Values already in last month's
#         Reference are never touched. "LV-JN-2027 no HIRING_FLG" sheet.
LV_2027_ONLY_IF_HIRING_FLG = True
# True -> same rule for JN-2027 (joiner): only YES where HIRING_FLG = YES.
JN_2027_ONLY_IF_HIRING_FLG = True
# True -> STATUS (status flag) = VACANT -> HIRING AGAINST PHYSICAL_RD made
#         blank (a vacant position is not hiring against a physical).
#         Runs before HIRING_FLG is derived from it and before the
#         LEAVER / JOINER rule above. "HAP blank (vacant)" sheet.
HAP_BLANK_IF_VACANT = True
# True -> the DEFAULT Comments_RD values below only apply where
#         HIRING_FLG = YES. On any other row (blank, NO, X, DEMISE, ...)
#         they are removed - also when they came from last month's
#         Reference. Other comments (DEMISE, Onboarded, ...) are kept.
#         Runs after the HIRING_FLG rules; the MR Workforce Planning
#         HIRING_STATUS (tracker) still runs after it.
#         "Comments_RD defaults removed" sheet.
COMMENTS_DEFAULTS_ONLY_IF_HIRING_FLG = True
COMMENTS_DEFAULTS_HIRING_ONLY = ["RAISE IJP", "AWAITING FRC APPROVAL"]
# Hiring Status when NOT OPCO approved (section 9I.3, after the tracker):
# HIRING_FLG = YES, STATUS_APPROVAL is not "OPCO APPROVED" and Hiring
# Status still BLANK after the weekly tracker -> Hiring Status = this value.
# A Hiring Status from the tracker always wins. "Hiring Status fallback" sheet.
HIRING_STATUS_FALLBACK_ENABLED = True
HIRING_STATUS_NOT_OPCO_VALUE = "AWAITING FRC APPROVAL"
# True -> EXCEPTION: a NEW position this month (in HC, not in last
#         month's Reference) with Sub Function Head Status Completed in
#         Appian is flagged even if PHYSICAL (HIRING_FLG / JOINER = YES,
#         LEAVER = YES and HIRING AGAINST PHYSICAL_RD = YES if PHYSICAL)
SFH_NEW_POSITIONS_EVEN_IF_PHYSICAL = True

# True  -> positions no longer in HC are removed from the Reference output
# False -> they stay in the Reference output (original behaviour);
#          they are always listed in the Exception Report
DROP_REMOVED_POSITIONS = False

# True  -> a blank GCB / Position Title / Work Location / ... in the HC
#          or Appian file does NOT wipe the value already in the
#          Reference (kept values are listed on "Blank values kept")
# False -> blanks in the source files overwrite the Reference
KEEP_VALUE_WHEN_SOURCE_BLANK = True   # <-- change to False to turn OFF

# True  -> the DEMISE outcome (Hyderabad) only for positions whose Sub
#          Function Head Status was blank in the PM file and is Completed
#          now (same trigger as the hiring outcome)
# False -> every Hyderabad position in HC with Sub Function Head Status =
#          Completed now, unless HIRING_FLG is already DEMISE in the PM file
DEMISE_ONLY_NEWLY_APPROVED = False    # <-- change to True to restrict

# Fields the script never changes - the output keeps exactly the values
# in the Reference Data file (reference_file above), e.g. the LV 2027
# fields. Case, spaces, "_" and "-" are
# ignored and "*" means "anything", so "LV*2027*" covers "LV 2027",
# "LV_2027_JAN", "LV JAN 2027", ...  Add more names here if needed.
DO_NOT_UPDATE_FIELDS = ["LV*2027*", "*2027*LV*", "LEAVER*2027*"]

# True  -> an Appian row goes to the position in this month's HC that
#          carries its FRC Code (when exactly one position does), even
#          when its Position ID / Existing Position ID is another position
# False -> Position ID / Existing Position ID first; the FRC Code only
#          when those are blank or not in this month's HC
APPIAN_FRC_FIRST = True   # <-- change to False to turn OFF

# NEW positions (not in last month's Reference) whose FRC Code matches
# their Appian row: ONLY these Appian fields are copied to them (on top
# of the APPIAN_CONFIG fields). Case, spaces, "_" and "-" are ignored.
# A blank in Appian does not wipe the HC value. Use [] to turn off.
APPIAN_NEW_POSITION_FIELDS = [
    "Role Type", "GCB Level", "Request Status", "Resource Name", "Exit Date",
    "Role Movement", "Sub Function Head Status", "COO Status", "OPCO Status",
]

# True -> after the Appian update, every position in this month's HC
#          whose FRC Code is in the Appian extract gets its BLANK Appian
#          fields (APPIAN_CONFIG fields + APPIAN_NEW_POSITION_FIELDS)
#          filled from the Appian row with that FRC Code. A value already
#          there is never overwritten. -> "Appian FRC fill" sheet.
APPIAN_FILL_BLANKS_BY_FRC = True   # <-- change to False to turn OFF

# NEW positions (section 9A.3):
#   TEAM_RD    -> NEW_POSITION_TEAM_RD
#   OLD_EMP_RD -> NEW_POSITION_OLD_EMP
#   MR_LEAD, Sub Team, Regional RD -> taken from the Functional Manager
#   in last month's Reference (first record with the same Functional
#   Manager; if none, the Functional Manager's own row)
NEW_POSITION_TEAM_RD = "MR"
NEW_POSITION_OLD_EMP = "NEW POSITION"

# STATUS_APPROVAL = OPCO APPROVED (section 9D.4) - BLANK fields only.
# Only the fields in OPCO_DEFAULT_FIELDS are filled in:
#   "LV-2027", "JN-2027" -> "YES" (LV 2027 is otherwise never updated;
#                           LV-2027 is never set on a vacant position)
#   "Candidate Name", "IJP Req ID" -> OPCO_TBD_VALUE   (not used now)
#   "Joiner Month" -> Exit Date + OPCO_JOINER_DAYS days (not used now)
# Add / delete names in this list to switch a default on or off.
OPCO_DEFAULT_FIELDS = ["LV-2027", "JN-2027"]
OPCO_TBD_VALUE = "TBD"
OPCO_JOINER_DAYS = 60

# WEEKLY HIRING TRACKER (section 9I.2, runs last) - optional input file
# (tracker_file above). The tracker is used ONLY for the fields listed
# in TRACKER_FIELDS - every other tracker column is ignored. For each
# position, the LATEST tracker row updates these Reference fields
# (tracker value not blank -> it replaces the Reference value; a blank
# in the tracker never wipes a value).
#   key   = the Reference column to update (case, spaces, "_" and "-"
#           ignored; a column not in the Reference is added)
#   value = the tracker column names to look for (same matching; the
#           first one found is used)
# To ADD a field: add a line, e.g.
#     "Offer Date": ["Offer Date", "Date of Offer"],
# To DELETE a field: delete its line (or put # in front of it).
# Fields updated from the tracker are also added to the MR Hiring Update.
TRACKER_FIELDS = {
    "Candidate Name": ["CANDIDATE_NAME_RD", "Candidate Name", "Candidate", "Selected Candidate",
                       "Name of Candidate"],
    "Joiner Month":   ["JOINER_MONTH", "Joining Date", "Date of Joining", "DOJ", "Expected Joining Date",
                       "Expected DOJ", "Joiner Date", "Joiner Month", "Joining Month"],
    "IJP Req ID":     ["IJP_REQ_ID_RD", "IJP Req Number", "IJP Req No", "IJP Req ID",
                       "IJP Requisition Number", "IJP Requisition ID", "IJP Number", "IJP ID",
                       "Req Number", "Req ID", "Requisition Number", "Requisition ID"],
    "Hiring Status":  ["HIRING_STATUS", "Hiring Status", "Recruitment Status", "Status"],
    # Comments_RD = the MR Workforce Planning HIRING_STATUS column
    "Comments_RD":    ["HIRING_STATUS", "Hiring Status", "Recruitment Status"],
}
# Sheet of the tracker / MR Workforce Planning file to read. Blank -> the
# first sheet that has a Position column and at least one TRACKER_FIELDS
# column (the header row may be below title rows - found automatically).
TRACKER_SHEET = ""
# HIRING TRACKER CONTROL FILE - one "<Field> exceptions" tab per
# tracker field, each listing only:
#   every Check = MISMATCH (final Reference value not what the tracker
#   step set / kept), plus the Results named here. Delete a Result from
#   this list to stop listing it; "Updated" / "Already the same" /
#   rows with Check = OK are never listed (they are counted in the
#   Summary). Rows blank in BOTH the Reference and the tracker are not
#   listed or counted at all - nothing to update.
#   "Blank in tracker - Reference value kept" = tracker blank but the
#   Reference has a value (only listed when the Reference has a value)
TRACKER_CONTROL_EXCEPTION_RESULTS = [
    "Blank in tracker - Reference value kept",
    "Skipped - position filled this month",
]
# TRACKER_FIELDS keys whose values are dates (written as dates)
TRACKER_DATE_FIELDS = ["Joiner Month"]
# The tracker takes PRECEDENCE for the TRACKER_FIELDS: it runs last and
# its value replaces whatever the earlier rules / last month set.
#   TRACKER_SKIP_FILLED_POSITIONS = False -> the tracker is applied to
#       positions filled this month as well (True = skip them)
#   TRACKER_BLANK_CLEARS_VALUE = True -> blank OR filled, the tracker
#       value is used: a blank tracker cell clears the Reference value
#       (False = a blank tracker cell keeps the Reference value)
TRACKER_SKIP_FILLED_POSITIONS = False
TRACKER_BLANK_CLEARS_VALUE = True
# TRACKER_FIELDS keys where a BLANK tracker cell always KEEPS the
# Reference value (even with TRACKER_BLANK_CLEARS_VALUE = True), so e.g.
# DEMISE / Onboarded / RAISE IJP in Comments_RD are not wiped.
TRACKER_KEEP_IF_BLANK_FIELDS = ["Comments_RD"]
# TRACKER_FIELDS keys updated from the tracker ONLY where HIRING_FLG =
# YES (final value). Other rows keep their value ("Skipped - HIRING_FLG
# not YES" in the control file).
TRACKER_HIRING_FLG_ONLY_FIELDS = ["Comments_RD"]
# Tracker fields are normally added to MR_Weekly automatically - except
# these (they appear in MR_Weekly only if listed in MR_HIRING_UPDATE_COLUMNS)
TRACKER_FIELDS_NOT_IN_MR_WEEKLY = ["Comments_RD"]
# True -> Comments_RD = OFFERED sets Committed Offer = YES only where
#         Committed Offer is BLANK; a value already there (e.g. ADV,
#         typed in the Reference) is kept. False = always overwritten.
COMMITTED_OFFER_KEEP_EXISTING = True
# True (with KEEP_EXISTING) -> an existing value gets "-YES" added:
#         ADV -> ADV-YES (a value already ending in -YES is left alone,
#         so running twice never gives ADV-YES-YES)
COMMITTED_OFFER_APPEND_YES = True
# A tracker row is matched to a position on Position Number ONLY - the
# first of these tracker columns found
TRACKER_POSITION_COLUMNS = ["Position Number", "Position ID", "Position No", "Position"]
# "Latest" row per position = the latest date in the first of these
# columns found in the tracker (a later row in the file wins a tie);
# no such column -> the last row in the file
TRACKER_DATE_COLUMNS = ["Updated Date", "Last Updated", "Last Updated Date", "Update Date",
                        "Week Ending", "Week End Date", "Week", "Status Date", "Date"]

# DATES IN THE EXCEL OUTPUTS - every date column in every output file
# and sheet is written as a real Excel date in this format. A column is
# a date column when its header is in DATE_COLUMNS / TRACKER_DATE_FIELDS /
# TRACKER_DATE_COLUMNS
# (also with _Pre / _Post etc.), or the word Date / DOJ / LWD is in it.
# Text that is not a date (e.g. TBD) is left as it is.
EXCEL_DATE_FORMAT = "mm/dd/yyyy"

# EXCEL TABLE - ONLY the MR_Weekly.xlsx file is written as an Excel
# table (Insert > Table) called "Positions": filter buttons, banded rows,
# and it can be referenced by name (e.g. =ROWS(Positions)). All other
# output files stay plain sheets with a filter row.
# False = MR_Weekly.xlsx is a plain sheet too.
MR_WEEKLY_AS_TABLE = True
# File name of the MR Weekly output (fixed name - replaced on every run)
MR_WEEKLY_FILE_NAME = "MR_Weekly.xlsx"
# FRC RECONCILIATION REPORT - historic FRC Codes left out of the
# reconciliation (both the Reference and Appian side). An FRC is left
# out when it CONTAINS one of these texts (case and spaces ignored,
# e.g. "REP/2025" matches "REP/2025/0012", "Rep/2025/7" and "WORK REP/2025/3").
# The rows left out are listed on the "Excluded_Historic_FRC" sheet.
# Empty list [] = nothing left out.
FRC_RECON_EXCLUDE_PATTERNS = ["REP/2025", "BTO/2024", "BTO/2025", "REP/2026/22022_OLD"]
MR_WEEKLY_TABLE_NAME = "Positions"
EXCEL_TABLE_STYLE = "TableStyleMedium2"

# MR_Weekly.xlsx rows: ONLY positions with HIRING_FLG = YES.
# True -> also adds every position in this month's HC whose FRC Code
#         is not in the Appian extract, marked "FRC not in Appian" = YES
#         in its own column. False (default) -> HIRING_FLG = YES only,
#         no extra column.
MR_WEEKLY_ADD_FRC_NOT_IN_APPIAN = False
MR_WEEKLY_FRC_FLAG_COL = "FRC not in Appian"
# Optional extra column in MR_Weekly.xlsx saying where each row's Appian
# details came from, or why they are blank. "" = no column (the counts
# are still printed in the run log); e.g. "Appian source" to add it.
MR_WEEKLY_APPIAN_SOURCE_COL = ""

# MR HIRING UPDATE FILE - the columns it contains, in this order.
# Edit this list to add / remove / re-order columns. Names are matched
# ignoring case, spaces, "_" and "-". A name not found in the Reference
# is skipped (listed in the run log). Position Number and HIRING_FLG are
# always included.
# Empty list [] -> the "Hiring Update" column on the Config sheet is used
# if there is one, else every column.
MR_HIRING_UPDATE_COLUMNS = [
    "Position Number",
    "STATUS_RD",
    "HIRING_FLG",
    "COMMITTED OFFER",
    "Position Title",
    "GCB",
    "Employee ID",
    "Employee Name",
    "Work Location",
    "Functional Manager Job Level Employee Name",
    "Functional Manager Position Level Employee Name",
    "MR_LEAD_RD",
    "TEAM_RD",
    "SUB_TEAM_RD",
    "REGION_RD",
    "OLD_EMP_RD",
    "Cost Center",
    "Functional Manager Job Level Employee ID",
    "FRC Code",
    "Role Type",
    "Request Status",
    "Resource Name",
    "Exit Date",
    "Role Movement",
    "Sub Function Head Status",
    "COO Status",
    "OPCO Status",
    "STATUS_APPROVAL",
    "HIRING AGAINST PHYSICAL_RD",
    "NEW_POSITION_FLG",
    "LWD",
    "CANDIDATE NAME_RD",
    "IJP_REQ_ID_RD",
    "JOINER_MONTH",
    "HIRING_STATUS",
    "LV-2027",
    "JN-2027",
]


# ------------------------------------------------------------
# RULES CONFIGURATION FILE (CONFIG_FILE above - optional)
#
# MR_Rules_Config.xlsx holds the rule switches and values of sections 1
# and 2. A value in the file OVERRIDES the value written in this script;
# a blank value keeps the script's value; no file -> this script's
# values are used. Sheets read (names / headers: case, spaces, "_" and
# "-" ignored):
#   Rules              Setting + Enabled (YES / NO)
#   Settings           Setting + Value (lists: comma separated)
#   Files              Setting + Path (blank = the path in this script)
#   MR_Weekly_Columns  Column (in order)    -> MR_HIRING_UPDATE_COLUMNS
#   Tracker_Fields     Reference field + Tracker column names + Is date
#                                          -> TRACKER_FIELDS / TRACKER_DATE_FIELDS
#   Column_Names       Setting + Header names accepted (comma separated)
# An unknown setting name or an invalid value (e.g. "MAYBE" for a
# YES / NO switch) is reported in the run log and the script's value is
# kept. The run log lists every setting read from the file and the
# value used ("RULES CONFIG USED").
# ------------------------------------------------------------

CONFIG_MESSAGES = []   # shown in the run log
CONFIG_ROWS = []       # (sheet, setting, value in the file)
CONFIG_USED = []       # (sheet, setting, value used, source)
_CONFIG_DONE = set()
_CONFIG_PATH_NAMES = {"reference_file", "hc_file", "appian_file", "leavers_file",
                      "tracker_file", "output_folder"}


def _cfg_key(text):
    return re.sub(r"[\s_\-]", "", str(text)).lower()


def _cfg_blank(v):
    if isinstance(v, (list, dict)):
        return False
    return v is None or (isinstance(v, float) and np.isnan(v)) or str(v).strip().lower() in ("", "nan", "none")


def _cfg_bool(v):
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    t = str(v).strip().upper()
    if t in ("TRUE", "YES", "Y", "1", "1.0", "ON"):
        return True
    if t in ("FALSE", "NO", "N", "0", "0.0", "OFF"):
        return False
    raise ValueError("use YES / NO or TRUE / FALSE")


def _cfg_list(v):
    return [x.strip() for x in re.split(r"[,;\n]", str(v)) if x.strip()]


def _cfg_convert(name, default, raw):
    if isinstance(default, bool):
        return _cfg_bool(raw)
    if isinstance(default, int):
        return int(float(raw))
    if isinstance(default, float):
        return float(raw)
    if isinstance(default, (list, tuple)):
        vals = list(raw) if isinstance(raw, list) else _cfg_list(raw)
        return [x.lower() for x in vals] if name == "NO_EMPLOYEE_VALUES" else vals
    if isinstance(default, dict):
        if isinstance(raw, dict):
            return raw
        raise ValueError("set on its own sheet")
    return str(raw).strip()


def _cfg_text(v):
    if isinstance(v, dict):
        return "; ".join(f"{k}: {', '.join(map(str, c))}" for k, c in v.items())
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v))
    return str(v)


def read_config_file(path):
    if not path or not os.path.exists(path):
        CONFIG_MESSAGES.append(f"Rules config file not found ({path}) - the values in this script are used.")
        return
    try:
        sheets = pd.read_excel(path, sheet_name=None, dtype=object)
    except Exception as err:
        CONFIG_MESSAGES.append(f"WARNING: rules config file could not be read ({err}) - "
                               "the values in this script are used.")
        return
    CONFIG_MESSAGES.append(f"Rules config file: {path}")

    def sheet(name):
        for _s, _df in sheets.items():
            if _cfg_key(_s) == _cfg_key(name):
                return _s, _df
        return None, None

    def col(df, *names):
        for n in names:
            for c in df.columns:
                if _cfg_key(c) == _cfg_key(n) or _cfg_key(c).startswith(_cfg_key(n)):
                    return c
        return None

    for sname, vnames in (("Rules", ("Enabled",)), ("Settings", ("Value",)),
                          ("Files", ("Path", "Value")),
                          ("Column_Names", ("Header names", "Value"))):
        s, df = sheet(sname)
        if df is None:
            continue
        sc, vc = col(df, "Setting"), col(df, *vnames)
        if sc is None or vc is None:
            CONFIG_MESSAGES.append(f"WARNING: config sheet '{s}' needs a 'Setting' and a "
                                   f"'{vnames[0]}' column - sheet ignored.")
            continue
        for _, r in df.iterrows():
            if not _cfg_blank(r[sc]):
                CONFIG_ROWS.append((s, str(r[sc]).strip(), r[vc]))

    s, df = sheet("MR_Weekly_Columns")
    if df is not None:
        c = col(df, "Column")
        if c is None:
            CONFIG_MESSAGES.append(f"WARNING: config sheet '{s}' needs a 'Column' column - sheet ignored.")
        else:
            vals = [str(v).strip() for v in df[c] if not _cfg_blank(v)]
            if vals:
                CONFIG_ROWS.append((s, "MR_HIRING_UPDATE_COLUMNS", vals))

    s, df = sheet("Tracker_Fields")
    if df is not None:
        fc, nc = col(df, "Reference field", "Field"), col(df, "Tracker column", "Tracker")
        dc = col(df, "Is date", "Date")
        if fc is None or nc is None:
            CONFIG_MESSAGES.append(f"WARNING: config sheet '{s}' needs 'Reference field' and "
                                   "'Tracker column names' columns - sheet ignored.")
        else:
            fields, dates = {}, []
            for _, r in df.iterrows():
                if _cfg_blank(r[fc]):
                    continue
                f = str(r[fc]).strip()
                fields[f] = _cfg_list(r[nc]) if not _cfg_blank(r[nc]) else [f]
                if dc is not None and not _cfg_blank(r[dc]):
                    try:
                        if _cfg_bool(r[dc]):
                            dates.append(f)
                    except ValueError:
                        CONFIG_MESSAGES.append(f"WARNING: config '{s}' - Is date '{r[dc]}' for "
                                               f"'{f}' is not YES / NO - treated as NO.")
            if fields:
                CONFIG_ROWS.append((s, "TRACKER_FIELDS", fields))
                CONFIG_ROWS.append((s, "TRACKER_DATE_FIELDS", dates))


def apply_config(final=False):
    # Settings already defined are applied; final=True (end of section
    # 2) -> anything still unknown is reported
    g = globals()
    for sname, name, raw in CONFIG_ROWS:
        if (sname, name) in _CONFIG_DONE:
            continue
        known = name in g and (name in _CONFIG_PATH_NAMES or
                               (re.fullmatch(r"[A-Z][A-Z0-9_]*", name) is not None
                                and not name.startswith("CONFIG")))
        if not known:
            if final:
                _CONFIG_DONE.add((sname, name))
                CONFIG_MESSAGES.append(f"WARNING: config sheet '{sname}' - unknown setting "
                                       f"'{name}' ignored (check the spelling).")
            continue
        _CONFIG_DONE.add((sname, name))
        default = g[name]
        if _cfg_blank(raw):
            CONFIG_USED.append((sname, name, _cfg_text(default), "script (blank in config)"))
            continue
        try:
            value = _cfg_convert(name, default, raw)
        except (ValueError, TypeError) as err:
            CONFIG_MESSAGES.append(f"WARNING: config sheet '{sname}' - {name} = '{raw}' is not valid "
                                   f"({err}); script value kept: {_cfg_text(default)}")
            CONFIG_USED.append((sname, name, _cfg_text(default), "script (config value not valid)"))
            continue
        g[name] = value
        CONFIG_USED.append((sname, name, _cfg_text(value),
                            "config" if value != default else "config (same as script)"))


read_config_file(CONFIG_FILE)
apply_config()   # section 1 settings (section 2 settings: end of section 2)


def resolve_file_pattern(path):
    # A path with "*" -> the newest matching file (Excel lock files ~$... ignored)
    if not path or "*" not in str(path):
        return path
    import glob
    hits = [h for h in glob.glob(path) if not os.path.basename(h).startswith("~$")]
    if not hits:
        CONFIG_MESSAGES.append(f"Note: no file matches {path}")
        return path
    newest = max(hits, key=os.path.getmtime)
    CONFIG_MESSAGES.append(f"File pattern {os.path.basename(path)} -> {newest}"
                           + (f" (newest of {len(hits)})" if len(hits) > 1 else ""))
    return newest


tracker_file = resolve_file_pattern(tracker_file)
leavers_file = resolve_file_pattern(leavers_file)

# ------------------------------------------------------------
# FILE PICKER
#
# If a path above is still the C:\YOUR_PATH placeholder, a Windows
# "Open" box pops up to choose that file - no need to type paths.
# ------------------------------------------------------------

def pick_file(title):
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)  # show the box in front of Jupyter
        path = filedialog.askopenfilename(
            title=title,
            filetypes=[("Excel files", "*.xlsx *.xlsm"), ("All files", "*.*")],
        )
        root.destroy()
    except Exception as err:
        raise RuntimeError(
            f"Could not open a file picker ({err}). "
            "Type the file paths in section 1 instead."
        )
    if not path:
        raise RuntimeError(f"No file chosen for: {title}")
    return path


if "YOUR_PATH" in reference_file:
    reference_file = pick_file("Select the REFERENCE DATA HIERARCHY file")
if "YOUR_PATH" in hc_file:
    hc_file = pick_file("Select the HC CURRENT MONTH file")
if "YOUR_PATH" in appian_file:
    appian_file = pick_file("Select the APPIAN file")

os.makedirs(output_folder, exist_ok=True)

timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

output_reference_file = os.path.join(
    output_folder, f"Reference_Data_Hierarchy_CM_{timestamp}.xlsx"
)
exception_file = os.path.join(
    output_folder, f"Exception_Report_{timestamp}.xlsx"
)
hiring_update_file = os.path.join(
    output_folder, MR_WEEKLY_FILE_NAME  # fixed name - replaced on every run
)
frc_reconciliation_file = os.path.join(
    output_folder, f"FRC_Reconciliation_Report_{timestamp}.xlsx"
)
tracker_control_file = os.path.join(
    output_folder, f"Hiring_Tracker_Control_{timestamp}.xlsx"
)
run_log_file = os.path.join(
    output_folder, f"Run_Log_{timestamp}.txt"
)


# ------------------------------------------------------------
# RUN LOG
#
# Everything printed (counts, warnings, errors) is shown on screen
# AND written to Run_Log_<timestamp>.txt in the output folder.
# ------------------------------------------------------------

class TeeToLog:
    def __init__(self, stream, log_path):
        self.stream = stream
        self.log_path = log_path

    def write(self, text):
        self.stream.write(text)
        # Open/append/close each time so the log is complete
        # even if the run stops with an error
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(text)

    def flush(self):
        self.stream.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


def original_stream(stream):
    # Unwrap a log set up by an earlier run (e.g. re-running a notebook cell)
    while hasattr(stream, "log_path"):
        stream = stream.stream
    return stream


sys.stdout = TeeToLog(original_stream(sys.stdout), run_log_file)
sys.stderr = TeeToLog(original_stream(sys.stderr), run_log_file)

print(f"Run started: {datetime.now():%d-%b-%Y %H:%M:%S}")
print(f"Reference file : {reference_file}")
print(f"HC file        : {hc_file}")
print(f"Appian file    : {appian_file}")
print(f"Tracker file   : {tracker_file}")


# ============================================================
# 2. COLUMN DEFINITIONS
# ============================================================

KEY_COL = "Position Number"
EMPLOYEE_NAME_COL = "Employee Name"
OLD_EMP_RD_COL = "OLD_EMP_RD"
# Other spellings of the OLD_EMP_RD column (case, spaces, "_" and "-" ignored)
OLD_EMP_RD_CANDIDATES = [
    OLD_EMP_RD_COL, "OLD_EMPLOYEE_RD", "OLD EMPLOYEE RD", "OLD EMP", "OLD EMPLOYEE",
    "OLD EMP NAME", "OLD EMPLOYEE NAME", "OLD_EMP_NAME_RD",
]
COMMENTS_RD_COL = "Comments_RD"
ONBOARDED_COMMENT = "Onboarded"
NEW_POSITION_FLAG_COL = "NEW_POSITION_FLAG"
# Value written to NEW_POSITION_FLAG for a position that is new this month
NEW_POSITION_FLAG_VALUE = "NEW POSITION"
# True: a flag already "YES" (from last month's Reference or the HC file)
# is changed to NEW_POSITION_FLAG_VALUE, so every new position shows the
# same text. DEMISE and any other value are left alone.
NEW_POSITION_FLAG_REPLACE_YES = True
# Other spellings of the same field (case, spaces, "_" and "-" are
# ignored when matching), so the existing column is always reused.
NEW_POSITION_FLAG_CANDIDATES = [
    NEW_POSITION_FLAG_COL, "NEW_POSITION_FLG", "NEW_POS_FLAG", "NEW_POS_FLG",
    "NEW_POSITION", "NEW_POSITION_YN",
]
# Status column (e.g. STATUS, STATUS_FLAG) - spelling-tolerant match
STATUS_CANDIDATES = ["STATUS", "STATUS_FLAG", "STATUS_FLG", "POSITION STATUS", "STATUS_RD"]
FILLED_STATUS_VALUE = "PHYSICAL"   # status given to a position once it is filled
VACANT_STATUS_VALUE = "VACANT"     # status given to a position that became vacant
# Names / IDs that mean "no employee" (the HC file uses "Unspecified")
NO_EMPLOYEE_VALUES = ["vacant", "unspecified"]
# Leaver column: exact names first, else any column starting with "LEAVER"
LEAVER_CANDIDATES = ["LEAVER", "LEAVERS", "LEAVER_RD", "LEAVER_FLG", "LEAVER FLAG", "LEAVER_FLAG_RD"]
OFFERED_COMMENT = "OFFERED"          # Comments_RD value that means an offer is committed
COMMITTED_OFFER_CANDIDATES = ["COMMITTED OFFER", "COMMITTED_OFFER_FLAG", "COMMITTED OFFER FLG"]
CANDIDATE_NAME_CANDIDATES = ["CANDIDATE NAME", "CANDIDATE", "CANDIDATE_NAME_RD"]
JOINER_MONTH_CANDIDATES = ["JOINER MONTH", "JOINERS MONTH", "JOINING MONTH", "JOINER_MONTH_RD"]
MR_LEAD_CANDIDATES = ["MR_LEAD", "MR LEAD", "MR_LEAD_RD", "MR LEAD NAME", "MR_LEAD_NAME"]
RESOURCE_NAME_CANDIDATES = ["Resource Name", "RESOURCE_NAME_RD", "Resource"]
HIRING_STATUS_CANDIDATES = ["HIRING STATUS", "HIRING_STATUS_RD", "RECRUITMENT STATUS"]
JOINING_DATE_CANDIDATES = ["JOINING DATE", "DATE OF JOINING", "DOJ", "JOINER DATE"]
IJP_REQ_ID_CANDIDATES = ["IJP REQ ID", "IJP REQUISITION ID", "IJP REQ", "IJP ID", "IJP_REQ_ID_RD",
                         "IJP REQUEST ID", "REQ ID", "REQUISITION ID"]
EXIT_DATE_CANDIDATES = ["Exit Date", "EXIT_DATE_RD", "Exit Dt"]
LV_2027_CANDIDATES = ["LV-2027", "LV 2027", "LV_2027", "LV2027", "LV-27", "LV 27"]
JN_2027_CANDIDATES = ["JN-2027", "JN 2027", "JN_2027", "JN2027", "JN-27", "JN 27"]
TEAM_RD_CANDIDATES = ["TEAM_RD", "TEAM RD", "TEAM"]
SUB_TEAM_CANDIDATES = ["SUB TEAM", "SUB_TEAM_RD", "SUB TEAM RD", "SUBTEAM", "SUB_TEAM"]
REGIONAL_RD_CANDIDATES = ["REGIONAL_RD", "REGIONAL RD", "REGION_RD", "REGION RD", "REGION", "REGIONAL"]
# Functional Manager key, in order of preference
# "Functional Manager" in every rule = this column (case, spaces, "_"
# and "-" ignored)
FUNCTIONAL_MANAGER_COL = "Functional Manager Position Level Employee Name"
# Functional Manager key for the new position defaults (9A.3):
# (column on the position, column on the manager's own row)
FM_KEY_CANDIDATES = [
    (FUNCTIONAL_MANAGER_COL, "Employee Name"),
]
# VACANT position, Sub Function Head approved AND Work Location in
# DEMISE_LOCATIONS -> DEMISE instead of hiring: HIRING_FLG and
# NEW_POSITION_FLAG = DEMISE, LEAVER blank, Comments_RD =
# DEMISE_VACANT_COMMENT, HIRING AGAINST PHYSICAL_RD blank. Occupied
# positions are never demised (normal hiring outcome).
# Location "like" Hyderabad: any location column (Work Location, Location,
# City, Site ...) containing one of these, any case, e.g. "Hyderabad -
# Hitec City", "IN-HYDERABAD". Names of 3 letters or fewer ("HYD") must be
# a whole word, so "Hyde Park" does not match.
DEMISE_LOCATIONS = ["Hyderabad", "HYD"]
DEMISE_VALUE = "DEMISE"
DEMISE_COMMENT = "Raise New Position"   # (not used now - DEMISE is for vacant positions only)
DEMISE_VACANT_COMMENT = "DEMISE"        # Comments_RD when the position is vacant
GCB_CANDIDATES = [
    "GCB", "Global Career Band", "GCB Level", "Position Global Career Band",
    "Position Career Band", "Career Band",
]
WORK_LOCATION_CANDIDATES = ["Work Location", "Location", "Work Location Name", "Position Location"]
POSITION_TITLE_CANDIDATES = ["Position Title", "Position Name"]
# Same field, different column name in the HC file (e.g. HC "Position
# Global Career Band" = Reference "GCB"): the HC column is read under
# the Reference's name, so new positions get the value and existing
# positions are compared.
HC_COLUMN_ALIASES = {
    "GCB": GCB_CANDIDATES,
    "Work Location": WORK_LOCATION_CANDIDATES,
    "Position Title": POSITION_TITLE_CANDIDATES,
}
# Position attributes: a BLANK in the HC / Appian file does not
# overwrite the value already in the Reference (see
# KEEP_VALUE_WHEN_SOURCE_BLANK). Employee fields (Employee ID, Employee
# Name, ...) are deliberately NOT listed, so a vacated position is
# still cleared.  "*" = any column starting with the name.
KEEP_WHEN_SOURCE_BLANK_OTHER = [
    "Job Summary", "FRC Code", "Job Code", "Job Category", "Workforce Plan ID",
    "Functional Manager*",
]
KEEP_WHEN_SOURCE_BLANK = (GCB_CANDIDATES + WORK_LOCATION_CANDIDATES + POSITION_TITLE_CANDIDATES
                          + KEEP_WHEN_SOURCE_BLANK_OTHER)
JOB_SUMMARY_COL = "Job Summary"
# Matched ignoring case, extra spaces, and "&" vs "and"
EXPECTED_JOB_SUMMARY = "Financial Insight & Advisory Support Specialist"

FRC_COL = "FRC Code"
POSITION_ID_COL = "Position ID"
# The FRC Code in the HC file is the "Workforce Plan ID" column. These
# names are tried in order (case, spaces, "_" and "-" ignored); if none
# is found, the HC column whose values look like FRC Codes (Rep/...,
# New/..., MIG-...) is used. The run log says which HC column was used.
HC_FRC_CANDIDATES = [
    "Workforce Plan ID", "Workforce Plan Id", "Workforce Plan",
    "FRC Code", "FRC", "FRC ID", "FRC Number", "FRC No", "Position FRC",
    "Position FRC Code", "Requisition FRC", "FRC Reference", "Requisition Number",
]
FRC_VALUE_PATTERN = r"^\s*(REP|NEW|MIG)[/_\-]"
# True -> the HC FRC (Workforce Plan ID) updates the Reference "FRC Code"
#         for every position in this month's HC where HC has a value
#         (blank in HC -> the Reference FRC Code is kept). MR_Weekly then
#         takes the FRC Code from the Reference. Changes -> "Other changes".
HC_FRC_UPDATES_REFERENCE = True

NUMERIC_COLUMNS = [
    "Position Number",
    "Position ID",
    "Existing Position ID",
    "Employee ID",
    "GCB",
    "GCB Level",
    "Global Career Band",
    "Position Global Career Band",
    "Position Career Band",
    "Functional Manager Position Level Position Number",
    "Functional Manager Job Level Employee ID",
]

DATE_COLUMNS = [
    "EXIT DATE",
    "Exit Date",
    "JOINER MONTH",
    "Joiners Month",
    "JOINER_MONTH_RD",
    "LWD",
    "LWD_Pre",
    "LWD_Post",
    "Termination Date",
    "Terminate Date",
]

DEFAULT_JOB_SUMMARY_EXCLUSIONS = [
    "Operations Leadership",
    "Business Finance - Modelling",
    "Bus Finance Asst - Modelling",
    "Risk Analytics and Modelling",
]

# Printed at the top of the run log - shows which copy of the script ran
SCRIPT_VERSION = "2026-12-29 (FRC reconciliation: historic REP/2025 FRCs left out)"

# ------------------------------------------------------------
# RULES CONFIGURATION FILE - section 2 settings (see section 1), then
# the lists built from them are rebuilt
# ------------------------------------------------------------
apply_config(final=True)
HC_COLUMN_ALIASES = {
    "GCB": GCB_CANDIDATES,
    "Work Location": WORK_LOCATION_CANDIDATES,
    "Position Title": POSITION_TITLE_CANDIDATES,
}
KEEP_WHEN_SOURCE_BLANK = (GCB_CANDIDATES + WORK_LOCATION_CANDIDATES + POSITION_TITLE_CANDIDATES
                          + KEEP_WHEN_SOURCE_BLANK_OTHER)
print(f"SCRIPT VERSION: {SCRIPT_VERSION}")
for _m in CONFIG_MESSAGES:
    print(_m)
if CONFIG_USED:
    print(f"RULES CONFIG USED ({len(CONFIG_USED)} setting(s) in the config file; "
          f"{sum(1 for r in CONFIG_USED if r[3] == 'config')} differ from the script):")
    for _sname, _name, _val, _src in CONFIG_USED:
        print(f"  [{_sname}] {_name} = {_val}   <- {_src}")


# ============================================================
# 3. HELPER FUNCTIONS
# ============================================================

def clean_columns(df):
    df = df.copy()
    df.columns = [str(c).replace("\xa0", " ").strip() for c in df.columns]
    return df


def clean_compare_value(value):
    if pd.isna(value):
        return ""
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        return value.strip()
    return value


def values_differ(old_val, new_val):
    # Compare as text so 1234 (number) and "1234" (text) are equal
    return str(clean_compare_value(old_val)) != str(clean_compare_value(new_val))


def clean_position_id_series(series):
    def clean_one(value):
        if pd.isna(value):
            return np.nan
        value = str(value).strip()
        if value == "" or value.lower() in ["nan", "none", "<na>"]:
            return np.nan
        # Remove trailing .0 from Excel numeric IDs
        if re.fullmatch(r"\d+\.0", value):
            value = value[:-2]
        # Numeric IDs: ignore spaces and leading zeros ("0051866881" = "51866881")
        digits = value.replace(" ", "")
        if digits.isdigit():
            value = digits.lstrip("0") or "0"
        return value

    return series.apply(clean_one).astype(object)


def clean_frc_series(series):
    return (
        series.fillna("")
        .astype(str)
        .str.replace("\xa0", " ", regex=False)
        .str.strip()
        .str.upper()
    )


def clean_text_series(series, lower=False):
    s = series.fillna("").astype(str).str.strip()
    return s.str.lower() if lower else s.str.upper()


def normalise_text(value):
    # Lower case, "&" read as "and", repeated / non-breaking spaces collapsed
    if pd.isna(value):
        return ""
    text = str(value).replace("\xa0", " ").lower().replace("&", " and ")
    return " ".join(text.split())


def is_blank_series(series):
    s = series.astype(str).str.strip().str.lower()
    return series.isna() | s.isin(["", "nan", "none", "nat", "<na>"])


def find_column(df, name):
    # Case-insensitive column match, e.g. "comments_rd" -> "Comments_RD"
    for col in df.columns:
        if str(col).strip().lower() == name.strip().lower():
            return col
    return None


def find_column_loose(df, candidates):
    # Like find_column, but also ignores spaces, "_" and "-",
    # e.g. "New Position Flag" matches "NEW_POSITION_FLAG"
    def key(name):
        return re.sub(r"[^a-z0-9]", "", str(name).lower())
    for name in candidates:
        for col in df.columns:
            if key(col) == key(name):
                return col
    return None


def find_column_prefix(df, candidates, prefix):
    # Exact (loose) match first, else the first column starting with prefix
    col = find_column_loose(df, candidates)
    if col is not None:
        return col
    key = re.sub(r"[^a-z0-9]", "", prefix.lower())
    for c in df.columns:
        if is_protected(c):
            continue  # never pick a protected field (e.g. "LEAVER 2027")
        if re.sub(r"[^a-z0-9]", "", str(c).lower()).startswith(key):
            return c
    return None


def find_functional_manager_col(df):
    # FUNCTIONAL_MANAGER_COL ("Functional Manager Position Level Employee
    # Name") first, else another Functional Manager name column, else any
    # Functional Manager column that is not an ID / number
    col = find_column_loose(df, [FUNCTIONAL_MANAGER_COL])
    if col is not None:
        return col
    for c in df.columns:
        if str(c).lower().startswith("functional manager") and "name" in str(c).lower():
            return c
    for c in df.columns:
        if (str(c).lower().startswith("functional manager")
                and not re.search(r"\bid\b|number", str(c).lower())):
            return c
    return None


def keep_when_blank(col):
    # Position-attribute column whose Reference value is kept when the
    # HC / Appian value is blank (see KEEP_WHEN_SOURCE_BLANK)
    key = re.sub(r"[^a-z0-9]", "", str(col).lower())
    for name in KEEP_WHEN_SOURCE_BLANK:
        k = re.sub(r"[^a-z0-9]", "", name.lower())
        if key == k or (name.endswith("*") and key.startswith(k)):
            return True
    return False

def is_protected(col):
    # Column listed in DO_NOT_UPDATE_FIELDS (e.g. "LV 2027", "LV_2027_JAN")
    key = re.sub(r"[^a-z0-9]", "", str(col).lower())
    for pattern in DO_NOT_UPDATE_FIELDS:
        parts = re.sub(r"[^a-z0-9*]", "", pattern.lower()).split("*")
        if re.fullmatch(".*".join(re.escape(p) for p in parts), key):
            return True
    return False


def is_demise_location(value):
    # "Hyderabad - Hitec City", "HYDERABAD", "IN-HYD" ... -> True
    text = normalise_text(value)
    tokens = re.split(r"[^a-z0-9]+", text)
    for name in DEMISE_LOCATIONS:
        n = normalise_text(name)
        if len(n) <= 3:
            if n in tokens:
                return True
        elif n in text:
            return True
    return False


def location_columns(df):
    # Every column that looks like a location (Work Location, Location,
    # City, Site, Office ...)
    return [c for c in df.columns if re.search(r"location|city|site|office", str(c).lower())]


def is_vacant(value):
    # "Vacant" or "Unspecified" (HC wording) both mean no employee
    return str(clean_compare_value(value)).strip().lower() in NO_EMPLOYEE_VALUES


def split_blank_keys(df, key_col):
    # Rows with no key cannot be indexed/de-duplicated safely,
    # so they are set aside and added back afterwards.
    has_key = df[key_col].notna()
    return df[has_key].copy(), df[~has_key].copy()


def drop_duplicate_keys(df, key_col, label):
    dupes = df[key_col].duplicated(keep="first")
    if dupes.any():
        print(
            f"WARNING: {dupes.sum()} duplicate {key_col} rows in {label} "
            "- only the first occurrence is used."
        )
    return df[~dupes].copy()


def apply_data_types(df):
    df = df.copy()

    for col in NUMERIC_COLUMNS:
        if col not in df.columns:
            continue

        cleaned = (
            df[col]
            .astype(str)
            .str.strip()
            .str.replace(r"\.0$", "", regex=True)
        )
        numeric = pd.to_numeric(cleaned, errors="coerce")
        blank = is_blank_series(df[col])

        # Only convert when nothing would be lost
        # (e.g. an alphanumeric ID keeps the column as text)
        lost = numeric.isna() & ~blank
        if numeric.notna().any() and not lost.any():
            df[col] = numeric.astype("Int64")
        elif lost.any():
            # Mixed column: numeric IDs become numbers,
            # alphanumeric IDs are kept exactly as they are
            numeric_ok = numeric.notna() & (numeric % 1 == 0)
            df[col] = df[col].astype(object)
            df.loc[numeric_ok, col] = numeric[numeric_ok].astype("int64")
            df.loc[blank, col] = None
            print(
                f"Note: '{col}' has {lost.sum()} non-numeric value(s) "
                "- those are kept as text."
            )

    for col in DATE_COLUMNS:
        if col not in df.columns:
            continue

        parsed = [to_date(v) for v in df[col]]
        lost = pd.Series([v is None for v in parsed], index=df.index)
        if not lost.any():
            df[col] = pd.to_datetime(pd.Series(parsed, index=df.index, dtype=object))
        else:
            print(
                f"Note: '{col}' kept as text - {lost.sum()} "
                "value(s) could not be read as dates."
            )

    return df


def to_date(value):
    # One cell -> date. 0, blanks and placeholder dates (01-Jan-1970,
    # 00-Jan-1900) become blank; Excel serial numbers are converted.
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return pd.NaT
    if isinstance(value, str):
        value = value.strip()
        if value.lower() in ["", "nan", "none", "nat", "<na>"]:
            return pd.NaT
        if re.fullmatch(r"\d+(\.0+)?", value):
            value = float(value)
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        if value <= 0:
            return pd.NaT
        date = pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(value))
    else:
        try:
            date = pd.to_datetime(value)
        except (TypeError, ValueError):
            return None  # not a date
    if pd.isna(date) or date.year <= 1970:
        return pd.NaT
    return date


HIGHLIGHT_FILL = PatternFill(fill_type="solid", fgColor="C6EFCE")  # light green


def highlight_cells(file_path, sheet_name, column_name, keys, key_col=None):
    # Light-green fill on <column_name> for rows whose key is in <keys>
    if not os.path.exists(file_path) or not keys:
        return 0
    key_col = key_col or KEY_COL
    wb = load_workbook(file_path)
    if sheet_name not in wb.sheetnames:
        return 0
    ws = wb[sheet_name]
    headers = {str(ws.cell(1, c).value).strip(): c for c in range(1, ws.max_column + 1)}
    if column_name not in headers or key_col not in headers:
        return 0
    keys = {str(k) for k in keys}
    count = 0
    for r in range(2, ws.max_row + 1):
        key = str(clean_compare_value(ws.cell(r, headers[key_col]).value))
        if key in keys:
            ws.cell(r, headers[column_name]).fill = HIGHLIGHT_FILL
            count += 1
    wb.save(file_path)
    return count


LEFT_ALIGN = Alignment(horizontal="left", vertical="center")


_DATE_WORD_RE = re.compile(r"(?<![a-z])(date|dates|doj|dob|lwd)(?![a-z])")
_DATE_SUFFIX_RE = re.compile(r"[ _-]*(pre|post|old|new|pm|cm|rd)$")


def is_date_header(header):
    # True when a column header is a date column (see EXCEL_DATE_FORMAT)
    if header is None:
        return False
    text = str(header).strip().lower()
    if _DATE_WORD_RE.search(text):
        return True
    known = {loose_name(c) for c in list(DATE_COLUMNS) + list(TRACKER_DATE_FIELDS)
             + list(TRACKER_DATE_COLUMNS)}
    base = text
    while True:
        if loose_name(base) in known:
            return True
        stripped = _DATE_SUFFIX_RE.sub("", base)
        if stripped == base or not stripped:
            return False
        base = stripped


def format_excel(file_path, table_name=None):
    # table_name given -> the sheet(s) are written as an Excel table
    # with that name (used only for MR_Weekly.xlsx)
    # Imported here so this works even if the import lines at the top
    # of the script are an older copy
    from datetime import date as date_type, datetime
    if not os.path.exists(file_path):
        return

    wb = load_workbook(file_path)

    header_fill = PatternFill(fill_type="solid", fgColor="DB0011")
    header_font = Font(color="FFFFFF", bold=True)

    for ws in wb.worksheets:
        if ws.max_row < 1:
            continue

        # Header formatting
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = LEFT_ALIGN

        # Every cell left aligned (text, numbers and dates)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = LEFT_ALIGN

        ws.freeze_panes = "A2"

        if ws.max_column > 0 and not table_name:
            ws.auto_filter.ref = ws.dimensions

        # Auto width
        for col_idx in range(1, ws.max_column + 1):
            max_length = 0
            for row_idx in range(1, min(ws.max_row, 5000) + 1):
                value = ws.cell(row=row_idx, column=col_idx).value
                if value is not None:
                    max_length = max(max_length, len(str(value)))
            width = min(max(max_length + 2, 10), 50)
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        # Numeric/date formatting
        header_map = {
            ws.cell(1, col).value: col for col in range(1, ws.max_column + 1)
        }

        for header in NUMERIC_COLUMNS:
            if header in header_map:
                col_idx = header_map[header]
                for row_idx in range(2, ws.max_row + 1):
                    cell = ws.cell(row=row_idx, column=col_idx)
                    if isinstance(cell.value, (int, float)):
                        # IDs: no thousands separator
                        cell.number_format = "0"

        # Dates: date columns -> real Excel dates; every date cell in
        # the sheet -> EXCEL_DATE_FORMAT (e.g. mm/dd/yyyy)
        for col_idx in range(1, ws.max_column + 1):
            _is_date_col = is_date_header(ws.cell(1, col_idx).value)
            for row_idx in range(2, ws.max_row + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                value = cell.value
                if _is_date_col and value is not None and not isinstance(value, (datetime, date_type)):
                    _d = to_date(value)
                    if _d is not None and not pd.isna(_d):
                        cell.value = _d.to_pydatetime()
                        value = cell.value
                if isinstance(value, (datetime, date_type)):
                    cell.number_format = EXCEL_DATE_FORMAT

    if table_name:
        add_excel_tables(wb, header_fill, header_font, first_table_name=table_name)

    wb.save(file_path)


def add_excel_tables(wb, header_fill=None, header_font=None, first_table_name=None):
    # Every sheet of the workbook -> Excel table(s); the first sheet's
    # table is called first_table_name (e.g. "Positions"), others are
    # named after their sheet. A sheet with several blocks
    # separated by an empty row (e.g. the control report Summary) gets
    # one table per block. Excel rules handled: unique table names with
    # no spaces, text + unique headers, at least one data row, and no
    # sheet-level filter next to a table.
    from openpyxl.worksheet.table import Table, TableStyleInfo

    used = {t.lower() for ws in wb.worksheets for t in ws.tables.keys()}

    def table_name(base):
        name = re.sub(r"[^A-Za-z0-9_]", "_", str(base)).strip("_") or "Table"
        if not re.match(r"[A-Za-z_]", name):
            name = "T_" + name
        # names that look like cell references (e.g. A1, R1C1) are not allowed
        if re.fullmatch(r"[A-Za-z]{1,3}\d+|[Rr]\d*[Cc]\d*", name):
            name = "T_" + name
        name = name[:200]
        candidate, n = name, 2
        while candidate.lower() in used:
            candidate, n = f"{name}_{n}", n + 1
        used.add(candidate.lower())
        return candidate

    for ws in wb.worksheets:
        if ws.max_row < 1 or ws.max_column < 1 or ws.tables:
            continue
        ws.auto_filter.ref = None

        # Blocks of rows separated by a fully empty row; the first row of
        # each block is its header (only split when a block's first row
        # is a text header row - normal data sheets stay one table)
        def row_empty(r):
            return all(ws.cell(r, c).value in (None, "") for c in range(1, ws.max_column + 1))

        blocks, start = [], 1
        r = 1
        while r <= ws.max_row:
            if row_empty(r) and r > start:
                nxt = r + 1
                while nxt <= ws.max_row and row_empty(nxt):
                    nxt += 1
                if nxt <= ws.max_row and all(
                        isinstance(ws.cell(nxt, c).value, str) or ws.cell(nxt, c).value is None
                        for c in range(1, ws.max_column + 1)) and ws.title.lower() == "summary":
                    blocks.append((start, r - 1))
                    start, r = nxt, nxt
                    continue
            r += 1
        blocks.append((start, ws.max_row))

        for b_i, (top, bottom) in enumerate(blocks):
            # columns in this block = up to the last non-empty header cell
            last_col = 0
            for c in range(1, ws.max_column + 1):
                if ws.cell(top, c).value not in (None, ""):
                    last_col = c
            if last_col == 0:
                continue
            # headers: text, not blank, unique
            seen = set()
            for c in range(1, last_col + 1):
                cell = ws.cell(top, c)
                h = str(cell.value).strip() if cell.value not in (None, "") else f"Column{c}"
                base, n = h, 2
                while h.lower() in seen:
                    h, n = f"{base} ({n})", n + 1
                seen.add(h.lower())
                cell.value = h
                if b_i > 0 and header_fill is not None:
                    cell.fill = header_fill
                    cell.font = header_font
            # a table needs at least one data row
            bottom = max(bottom, top + 1)
            ref = f"A{top}:{get_column_letter(last_col)}{bottom}"
            base = (first_table_name if first_table_name and ws is wb.worksheets[0] and b_i == 0
                    else ws.title if b_i == 0 else f"{ws.title}_{b_i + 1}")
            table = Table(displayName=table_name(base), ref=ref)
            table.tableStyleInfo = TableStyleInfo(name=EXCEL_TABLE_STYLE, showRowStripes=True,
                                                  showColumnStripes=False,
                                                  showFirstColumn=False, showLastColumn=False)
            ws.add_table(table)


# ============================================================
# 4. CONFIG HELPERS
# ============================================================

def get_config_list(config_df, candidate_columns):
    for col in candidate_columns:
        if col in config_df.columns:
            values = []
            for value in config_df[col]:
                if pd.notna(value):
                    value = str(value).strip()
                    if value:
                        values.append(value)
            if values:
                return values
    return []


def get_export_column_order(config_df):
    return get_config_list(
        config_df, ["Fields", "Field", "Column", "Column Name"]
    )


def apply_column_sequence(df, requested_order):
    if not requested_order:
        return df
    first = [c for c in requested_order if c in df.columns]
    remaining = [c for c in df.columns if c not in first]
    return df[first + remaining]


def get_appian_config(appian_config_df):
    config = clean_columns(appian_config_df)
    field_col = config.columns[0]

    fields = []
    primary_key = None

    for _, row in config.iterrows():
        field = row.get(field_col)
        if pd.isna(field):
            continue
        field = str(field).strip()
        if not field:
            continue

        fields.append(field)

        # Second column contains Primary_Key marker
        if len(config.columns) > 1:
            marker = row.get(config.columns[1])
            if pd.notna(marker) and str(marker).strip().lower() == "primary_key":
                primary_key = field

    if primary_key is None:
        primary_key = "Position ID"

    return primary_key, fields


def loose_name(name):
    # Column name with case, spaces, "_" and "-" ignored
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


# APPIAN_CONFIG columns: the field names ("Field", or else the first
# column) and, optionally, the Appian column name when it differs
APPIAN_FIELD_COLUMN_CANDIDATES = [
    "Field", "Fields", "Field Name", "Reference Field", "Reference Column",
    "Column", "Column Name",
]
APPIAN_NAME_CANDIDATES = [
    "Appian Field", "Appian Column", "Appian Name", "Appian Field Name",
    "Appian Column Name", "Source Field", "Source Column",
]


def get_appian_field_map(appian_config_df, appian_columns):
    # APPIAN_CONFIG -> [(field, Appian column name or None)], in sheet
    # order. A sheet without a header row loses its first field to the
    # header, so the header is kept as a field when the Appian extract
    # has a column of that name.
    config = clean_columns(appian_config_df)
    if len(config.columns) == 0:
        return []
    field_col = find_column_loose(config, APPIAN_FIELD_COLUMN_CANDIDATES)
    has_header = field_col is not None
    if field_col is None:
        field_col = config.columns[0]
    name_col = find_column_loose(config, APPIAN_NAME_CANDIDATES)
    if name_col == field_col:
        name_col = None

    pairs = []
    if not has_header and loose_name(field_col) in {loose_name(c) for c in appian_columns}:
        pairs.append((str(field_col).strip(), None))
    for _, row in config.iterrows():
        field = row.get(field_col)
        if pd.isna(field) or not str(field).strip():
            continue
        name = row.get(name_col) if name_col is not None else None
        if (name is None or pd.isna(name) or not str(name).strip()
                or str(name).strip().lower() == "primary_key"):
            name = None
        pairs.append((str(field).strip(), None if name is None else str(name).strip()))

    unique, seen = [], set()
    for field, name in pairs:
        if loose_name(field) not in seen:
            seen.add(loose_name(field))
            unique.append((field, name))
    return unique


def get_job_summary_exclusions(config_df):
    # Add a "Job Summary Exclusions" column on the Config sheet to
    # maintain this list without editing the script.
    exclusions = get_config_list(
        config_df,
        ["Job Summary Exclusions", "Job Summary Exclusion", "JOB_SUMMARY_EXCLUSIONS"],
    ) or DEFAULT_JOB_SUMMARY_EXCLUSIONS

    return {normalise_text(x) for x in exclusions}


def get_hiring_update_columns(config_df):
    # If not available, all columns are used later.
    return get_config_list(
        config_df, ["Hiring Update", "MR Hiring Update", "Hiring_Update"]
    )


# ============================================================
# 5. READ INPUT FILES
# ============================================================

reference_xls = pd.ExcelFile(reference_file)
reference_sheet = reference_xls.sheet_names[0]

for candidate in ["Reference_Data", "Reference Data", "Reference_Data_PM"]:
    if candidate in reference_xls.sheet_names:
        reference_sheet = candidate
        break

ref_df = pd.read_excel(reference_file, sheet_name=reference_sheet)
config_df = pd.read_excel(reference_file, sheet_name="Config")
appian_config_df = pd.read_excel(reference_file, sheet_name="APPIAN_CONFIG")
new_migrations_df = pd.read_excel(reference_file, sheet_name="New_Migrations")

hc_df = pd.read_excel(hc_file)
appian_df = pd.read_excel(appian_file)

ref_df = clean_columns(ref_df)
config_df = clean_columns(config_df)
appian_config_df = clean_columns(appian_config_df)
new_migrations_df = clean_columns(new_migrations_df)
hc_df = clean_columns(hc_df)

# Fields never updated (DO_NOT_UPDATE_FIELDS, e.g. the LV 2027 fields)
protected_cols = [c for c in ref_df.columns if is_protected(c)]
if protected_cols:
    print(f"Fields never updated (kept as in the Reference Data, "
          f"{os.path.basename(str(reference_file))}): {', '.join(protected_cols)}")
else:
    print(f"Note: no field matching {' / '.join(DO_NOT_UPDATE_FIELDS)} in the Reference "
          "- add the exact names to DO_NOT_UPDATE_FIELDS (section 1) if needed.")

# ------------------------------------------------------------
# HC EMPLOYEE NAME
# The HC report has "Employee First Name" + "Employee Last Name"
# instead of "Employee Name". Build "Employee Name" from them so the
# Reference is updated, and use "Vacant" when the HC shows no employee
# (blank / "Unspecified").
# ------------------------------------------------------------
hc_name_col = find_column_loose(hc_df, [EMPLOYEE_NAME_COL, "Employee Full Name", "Full Name"])
hc_first_col = find_column_loose(hc_df, ["Employee First Name", "First Name"])
hc_last_col = find_column_loose(hc_df, ["Employee Last Name", "Last Name"])


def hc_name_part(series):
    s = series.fillna("").astype(str).str.strip()
    return s.where(~s.str.lower().isin(NO_EMPLOYEE_VALUES + ["nan"]), "")


if hc_name_col is not None:
    names = hc_name_part(hc_df[hc_name_col])
elif hc_first_col is not None or hc_last_col is not None:
    first = hc_name_part(hc_df[hc_first_col]) if hc_first_col else ""
    last = hc_name_part(hc_df[hc_last_col]) if hc_last_col else ""
    names = (first + " " + last).str.strip()
    print(f"HC Employee Name built from '{hc_first_col}' + '{hc_last_col}'")
else:
    names = None
    print("WARNING: no Employee Name / First Name / Last Name column in HC.")

if names is not None:
    if hc_name_col is not None and hc_name_col != EMPLOYEE_NAME_COL:
        hc_df = hc_df.drop(columns=[hc_name_col])
    hc_df[EMPLOYEE_NAME_COL] = names.where(names != "", "Vacant")

# ------------------------------------------------------------
# FRC CODE COLUMN IN THE HC FILE (any header - see HC_FRC_CANDIDATES)
# ------------------------------------------------------------
def find_hc_frc_column(df):
    _c = find_column_loose(df, HC_FRC_CANDIDATES)
    if _c is not None:
        return _c, "by name"
    best, best_share = None, 0.0
    for _c in df.columns:
        if _c == KEY_COL:
            continue
        _v = df[_c].dropna().astype(str).str.strip()
        _v = _v[_v != ""]
        if len(_v) == 0:
            continue
        _share = _v.str.upper().str.match(FRC_VALUE_PATTERN).mean()
        if _share > best_share:
            best, best_share = _c, _share
    if best is not None and best_share >= 0.3:
        return best, f"by its values ({best_share:.0%} look like FRC Codes)"
    return None, ""


hc_frc_col, _hc_frc_how = find_hc_frc_column(hc_df)
if hc_frc_col is None:
    print("WARNING: no FRC Code column found in the HC file - new positions get no FRC "
          "Code from HC and Appian rows cannot be matched to them on FRC Code. Add the "
          "HC column name to HC_FRC_CANDIDATES (section 2).")
else:
    print(f"HC FRC Code column: '{hc_frc_col}' (found {_hc_frc_how})")

# ------------------------------------------------------------
# HC COLUMN NAMES -> REFERENCE COLUMN NAMES
# e.g. HC "Position Global Career Band" is the Reference's "GCB".
# Without this, new positions would get a blank GCB (the HC column
# name does not match) and existing positions would never be compared.
# ------------------------------------------------------------
for _label, _aliases in HC_COLUMN_ALIASES.items():
    _ref_col = find_column_loose(ref_df, _aliases)
    if _ref_col is None or _ref_col in hc_df.columns:
        continue  # no such column in the Reference / HC already uses the same name
    _hc_col = find_column_loose(hc_df, [_ref_col] + _aliases)
    if _hc_col is not None and _hc_col not in ref_df.columns:
        hc_df = hc_df.rename(columns={_hc_col: _ref_col})
        print(f"HC column '{_hc_col}' read as Reference column '{_ref_col}'")

appian_df = clean_columns(appian_df)


# ============================================================
# 6. CLEAN PRIMARY KEYS
# ============================================================

ref_df[KEY_COL] = clean_position_id_series(ref_df[KEY_COL])
hc_df[KEY_COL] = clean_position_id_series(hc_df[KEY_COL])

hc_blank_keys = hc_df[KEY_COL].isna().sum()
if hc_blank_keys:
    print(
        f"WARNING: {hc_blank_keys} HC row(s) have a blank {KEY_COL} "
        "and cannot be matched."
    )


# ============================================================
# 7. IDENTIFY REMOVED / COMMON / NEW POSITIONS
# ============================================================

ref_keys = set(ref_df[KEY_COL].dropna())
hc_keys = set(hc_df[KEY_COL].dropna())

removed_keys = ref_keys - hc_keys
new_keys = hc_keys - ref_keys
common_keys = ref_keys & hc_keys

positions_removed_df = ref_df[ref_df[KEY_COL].isin(removed_keys)].copy()


# ============================================================
# 8. NEW POSITIONS ADDED FROM CM
# ============================================================

# NEW_POSITION_FLAG: NEW_POSITION_FLAG_VALUE ("NEW POSITION") for positions that did not exist last month.
# The EXISTING flag column in the Reference is used (no new column is
# ever created). Flags already present (on existing rows, or a value
# already on the new row) are kept, never overwritten.
updated_ref_df = ref_df.copy()
new_flag_col = find_column_loose(updated_ref_df, NEW_POSITION_FLAG_CANDIDATES)

new_positions_df = hc_df[hc_df[KEY_COL].isin(new_keys)].copy()
new_positions_df = drop_duplicate_keys(new_positions_df, KEY_COL, "HC new positions")

# New positions: FRC Code from the HC FRC column (when its header is not
# the Reference's FRC Code column name)
_ref_frc_name = find_column_loose(updated_ref_df, [FRC_COL])
if (_ref_frc_name is not None and hc_frc_col is not None and hc_frc_col in new_positions_df.columns
        and hc_frc_col != _ref_frc_name):
    if _ref_frc_name not in new_positions_df.columns:
        new_positions_df[_ref_frc_name] = ""
    _np_blank = is_blank_series(new_positions_df[_ref_frc_name])
    new_positions_df.loc[_np_blank, _ref_frc_name] = new_positions_df.loc[_np_blank, hc_frc_col]
    print(f"New positions: FRC Code taken from HC column '{hc_frc_col}' for "
          f"{int((_np_blank & ~is_blank_series(new_positions_df[hc_frc_col])).sum())} position(s)")

if new_flag_col is None:
    print(f"WARNING: no '{NEW_POSITION_FLAG_COL}' column in the Reference - "
          "new positions not flagged (no column added).")
else:
    print(f"New position flag column: '{new_flag_col}'")
    # If HC also carries the flag (any spelling), line it up with the Reference column
    hc_flag_col = find_column_loose(new_positions_df, NEW_POSITION_FLAG_CANDIDATES)
    if hc_flag_col is not None and hc_flag_col != new_flag_col:
        new_positions_df = new_positions_df.drop(columns=[new_flag_col], errors="ignore")
        new_positions_df = new_positions_df.rename(columns={hc_flag_col: new_flag_col})
    if new_flag_col not in new_positions_df.columns:
        new_positions_df[new_flag_col] = ""
    new_positions_df[new_flag_col] = new_positions_df[new_flag_col].astype(object)
    flag_blank = is_blank_series(new_positions_df[new_flag_col])
    new_positions_df.loc[flag_blank, new_flag_col] = NEW_POSITION_FLAG_VALUE
    print(f"New positions this month: {len(new_positions_df)} "
          f"({int(flag_blank.sum())} flagged {NEW_POSITION_FLAG_VALUE}, "
          f"{int((~flag_blank).sum())} kept existing flag)")

for col in updated_ref_df.columns:
    if col not in new_positions_df.columns:
        new_positions_df[col] = ""

new_positions_df = new_positions_df[updated_ref_df.columns]

updated_ref_df = pd.concat([updated_ref_df, new_positions_df], ignore_index=True)

# Object dtype so cells can take any value during the updates below
updated_ref_df = updated_ref_df.astype(object)

# Rows with a blank Position Number are set aside and added back
# after the HC and Appian updates (sections 9 and 9A.2)
updated_ref_df, ref_blank_key_rows = split_blank_keys(updated_ref_df, KEY_COL)

if len(ref_blank_key_rows):
    print(
        f"Note: {len(ref_blank_key_rows)} Reference row(s) have a blank "
        f"{KEY_COL} - kept as-is, not updated from HC/Appian."
    )


# ============================================================
# 9. UPDATE CHANGED FIELDS FROM HEADCOUNT AND AUDIT
# ============================================================

other_changes = []
blanks_kept = []  # position attributes blank in HC / Appian, Reference value kept
onboarded_count = 0
filled_keys = set()  # vacant last month, filled this month

# Use the existing comments column if present (any case), else create it
comments_col = find_column(updated_ref_df, COMMENTS_RD_COL)
if comments_col is None:
    comments_col = COMMENTS_RD_COL
    updated_ref_df[comments_col] = ""
    print(f"Note: '{COMMENTS_RD_COL}' not found in Reference - column added.")

updated_ref_df = drop_duplicate_keys(updated_ref_df, KEY_COL, "Reference")
hc_unique_df = drop_duplicate_keys(hc_df.dropna(subset=[KEY_COL]), KEY_COL, "HC")

updated_ref_df = updated_ref_df.set_index(KEY_COL)
hc_indexed = hc_unique_df.set_index(KEY_COL)

# --------------------------------------------------------
# VACANT LAST MONTH -> FILLED THIS MONTH (checked per Position Number)
#
# Vacant in PM : Employee Name = Vacant or blank, OR Status = VACANT
# Filled in CM : HC Employee Name is a real name (not Vacant / blank)
#                AND HC Status (if HC has one) is not VACANT
# Every position vacant in PM, and every position whose employee
# changed, is listed on the "Filled-Changed check" sheet with the
# outcome, so each Position Number can be checked.
# --------------------------------------------------------
pm_status_col = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
hc_status_col = find_column_loose(hc_indexed, STATUS_CANDIDATES)
hc_emp_id_col = find_column_loose(hc_indexed, ["Employee ID", "EmployeeID", "Emp ID"])
ref_emp_id_col = find_column_loose(updated_ref_df, ["Employee ID", "EmployeeID", "Emp ID"])
vacant_pm_check = []
vacated_keys = set()  # occupied last month, vacant this month


def is_vacant_or_blank(value):
    return is_vacant(value) or clean_compare_value(value) == ""


# OLD_EMP_RD column - any spelling (OLD_EMP_RD, Old Emp RD, OLD EMPLOYEE RD ...)
old_emp_ref_col = find_column_loose(updated_ref_df, OLD_EMP_RD_CANDIDATES)
old_emp_from_prev = 0
if old_emp_ref_col is None:
    print(f"WARNING: no '{OLD_EMP_RD_COL}' column in the Reference "
          f"({' / '.join(OLD_EMP_RD_CANDIDATES)}) - OLD_EMP_RD not updated. "
          "Add the exact name to OLD_EMP_RD_CANDIDATES (section 2).")
else:
    print(f"OLD_EMP_RD column: '{old_emp_ref_col}'")

common_columns = [
    c for c in updated_ref_df.columns
    if c in hc_indexed.columns and c != new_flag_col  # existing flags are never overwritten
    and not is_protected(c)                           # DO_NOT_UPDATE_FIELDS (e.g. LV 2027)
]

for pos in common_keys:
    if pos not in updated_ref_df.index or pos not in hc_indexed.index:
        continue

    old_emp_rd = ""
    if old_emp_ref_col is not None:
        old_emp_rd = clean_compare_value(updated_ref_df.at[pos, old_emp_ref_col])

    change_record = {
        KEY_COL: clean_compare_value(pos),
        OLD_EMP_RD_COL: old_emp_rd,
    }
    has_change = False

    # Last month's employee / status, read before HC overwrites them
    prev_employee = ""
    if EMPLOYEE_NAME_COL in updated_ref_df.columns:
        prev_employee = updated_ref_df.at[pos, EMPLOYEE_NAME_COL]
    prev_status = (
        clean_compare_value(updated_ref_df.at[pos, pm_status_col])
        if pm_status_col is not None else ""
    )
    vacant_last_month = (
        is_vacant_or_blank(prev_employee) or str(prev_status).upper() == "VACANT"
    )
    prev_emp_id = (
        clean_compare_value(updated_ref_df.at[pos, ref_emp_id_col])
        if ref_emp_id_col is not None else ""
    )

    for col in common_columns:
        old_val = updated_ref_df.at[pos, col]
        new_val = hc_indexed.at[pos, col]

        if values_differ(old_val, new_val):
            # Position attribute blank in HC -> Reference value kept
            if (KEEP_VALUE_WHEN_SOURCE_BLANK and keep_when_blank(col)
                    and clean_compare_value(new_val) == ""):
                blanks_kept.append({
                    KEY_COL: clean_compare_value(pos),
                    EMPLOYEE_NAME_COL: clean_compare_value(
                        hc_indexed.at[pos, EMPLOYEE_NAME_COL]
                        if EMPLOYEE_NAME_COL in hc_indexed.columns else prev_employee
                    ),
                    "Field": col,
                    "Value kept": clean_compare_value(old_val),
                    "Blank in": "HC",
                })
                continue
            change_record[f"{col}_Pre"] = clean_compare_value(old_val)
            change_record[f"{col}_Post"] = clean_compare_value(new_val)
            updated_ref_df.at[pos, col] = clean_compare_value(new_val)
            has_change = True

    # --------------------------------------------------------
    # OLD_EMP_RD
    #
    # Employee in HC this month       -> OLD_EMP_RD = the HC Employee Name
    #                                    (updated even if a name was there)
    # Vacant this month:
    #   OLD_EMP_RD has a value        -> kept as it is
    #   OLD_EMP_RD blank              -> last month's Employee Name (the
    #                                    employee who left), when there was one
    # --------------------------------------------------------
    if old_emp_ref_col is not None and EMPLOYEE_NAME_COL in hc_indexed.columns:
        current_employee = clean_compare_value(
            hc_indexed.at[pos, EMPLOYEE_NAME_COL]
        )
        if not is_vacant_or_blank(current_employee):
            updated_ref_df.at[pos, old_emp_ref_col] = current_employee
        elif old_emp_rd == "" and not is_vacant_or_blank(prev_employee):
            updated_ref_df.at[pos, old_emp_ref_col] = clean_compare_value(prev_employee)
            old_emp_from_prev += 1

    # --------------------------------------------------------
    # Comments_RD
    #
    # Vacant last month and occupied this month -> "Onboarded"
    # --------------------------------------------------------
    # A different employee this month (Employee ID changed, or name
    # changed when no ID) is treated the same as vacant -> filled.
    employee_changed = False
    if EMPLOYEE_NAME_COL in hc_indexed.columns and not vacant_last_month:
        cur_name = hc_indexed.at[pos, EMPLOYEE_NAME_COL]
        cur_id = (clean_compare_value(hc_indexed.at[pos, hc_emp_id_col])
                  if hc_emp_id_col is not None else "")
        if not is_vacant_or_blank(cur_name):
            if prev_emp_id != "" and cur_id != "" and not is_vacant(cur_id):
                employee_changed = values_differ(prev_emp_id, cur_id)
            else:
                employee_changed = normalise_text(prev_employee) != normalise_text(cur_name)

    if EMPLOYEE_NAME_COL in hc_indexed.columns and (vacant_last_month or employee_changed):
        current_employee = hc_indexed.at[pos, EMPLOYEE_NAME_COL]
        cur_status = (
            clean_compare_value(hc_indexed.at[pos, hc_status_col])
            if hc_status_col is not None else ""
        )
        filled_now = (
            not is_vacant_or_blank(current_employee)
            and str(cur_status).upper() != "VACANT"
        )
        vacant_pm_check.append({
            KEY_COL: clean_compare_value(pos),
            "Change": "Employee changed" if employee_changed else "Vacant last month",
            "PM Employee ID": prev_emp_id,
            "PM Employee Name": clean_compare_value(prev_employee),
            "PM Status": prev_status,
            "In HC": "YES",
            "HC Employee Name": clean_compare_value(current_employee),
            "HC Employee ID": (clean_compare_value(hc_indexed.at[pos, hc_emp_id_col])
                               if hc_emp_id_col is not None else ""),
            "HC Status": cur_status,
            "Filled this month": "YES" if filled_now else "NO",
        })

        if filled_now:
            change_record[f"{comments_col}_Pre"] = clean_compare_value(
                updated_ref_df.at[pos, comments_col]
            )
            change_record[f"{comments_col}_Post"] = ONBOARDED_COMMENT
            updated_ref_df.at[pos, comments_col] = ONBOARDED_COMMENT
            onboarded_count += 1
            filled_keys.add(pos)
            has_change = True

    # --------------------------------------------------------
    # Occupied last month and vacant this month -> vacated
    # --------------------------------------------------------
    if (
        EMPLOYEE_NAME_COL in hc_indexed.columns
        and not vacant_last_month
        and is_vacant_or_blank(hc_indexed.at[pos, EMPLOYEE_NAME_COL])
    ):
        vacated_keys.add(pos)

    if has_change:
        other_changes.append(change_record)

updated_ref_df = updated_ref_df.reset_index()

# ------------------------------------------------------------
# HC FRC (Workforce Plan ID) -> Reference FRC Code
# Every position in this month's HC with an FRC in HC: the Reference
# FRC Code becomes the HC value (blank in HC -> Reference value kept).
# Only needed when the HC column has another name than the Reference's
# FRC Code column (same name -> already updated with the other columns).
# ------------------------------------------------------------
_ref_frc_name = find_column_loose(updated_ref_df, [FRC_COL])
if (HC_FRC_UPDATES_REFERENCE and hc_frc_col is not None and _ref_frc_name is not None
        and hc_frc_col != _ref_frc_name and hc_frc_col in hc_unique_df.columns):
    _hc_frc_map = {}
    for _k, _v in zip(hc_unique_df[KEY_COL], hc_unique_df[hc_frc_col]):
        _v = str(clean_compare_value(_v)).strip()
        if pd.notna(_k) and _v:
            _hc_frc_map[_k] = _v
    updated_ref_df[_ref_frc_name] = updated_ref_df[_ref_frc_name].astype(object)
    _n_frc_changed = 0
    for _idx in updated_ref_df.index:
        _k = updated_ref_df.at[_idx, KEY_COL]
        if _k not in _hc_frc_map:
            continue
        _old = str(clean_compare_value(updated_ref_df.at[_idx, _ref_frc_name])).strip()
        _new = _hc_frc_map[_k]
        if _old.upper() == _new.upper():
            continue  # same FRC (case ignored)
        updated_ref_df.at[_idx, _ref_frc_name] = _new
        _n_frc_changed += 1
        other_changes.append({
            KEY_COL: clean_compare_value(_k),
            f"{_ref_frc_name}_Pre": _old,
            f"{_ref_frc_name}_Post": _new,
        })
    print(f"FRC Code updated from HC '{hc_frc_col}': {_n_frc_changed} position(s) changed "
          f"({len(_hc_frc_map)} position(s) in HC have an FRC; blank in HC -> Reference kept)")

# ------------------------------------------------------------
# NEW_POSITION_FLAG "YES" -> NEW_POSITION_FLAG_VALUE ("NEW POSITION")
# A "YES" already in last month's Reference (or in the HC file) would
# otherwise be kept as it is. Only "YES" is changed; DEMISE etc. kept.
# ------------------------------------------------------------
if (NEW_POSITION_FLAG_REPLACE_YES and new_flag_col is not None
        and new_flag_col in updated_ref_df.columns
        and str(NEW_POSITION_FLAG_VALUE).strip().upper() != "YES"):
    updated_ref_df[new_flag_col] = updated_ref_df[new_flag_col].astype(object)
    _np_yes = clean_text_series(updated_ref_df[new_flag_col]) == "YES"
    for _idx in updated_ref_df.index[_np_yes]:
        other_changes.append({
            KEY_COL: clean_compare_value(updated_ref_df.at[_idx, KEY_COL]),
            f"{new_flag_col}_Pre": str(clean_compare_value(updated_ref_df.at[_idx, new_flag_col])).strip(),
            f"{new_flag_col}_Post": NEW_POSITION_FLAG_VALUE,
        })
    updated_ref_df.loc[_np_yes, new_flag_col] = NEW_POSITION_FLAG_VALUE
    print(f"{new_flag_col}: {int(_np_yes.sum())} position(s) changed from YES to "
          f"'{NEW_POSITION_FLAG_VALUE}'")

other_changes_df = pd.DataFrame(other_changes)

# Positions vacant in PM that are not in this month's HC at all
for _, row in ref_df[ref_df[KEY_COL].isin(removed_keys)].iterrows():
    prev_status = clean_compare_value(row[pm_status_col]) if pm_status_col is not None else ""
    if is_vacant_or_blank(row.get(EMPLOYEE_NAME_COL, "")) or str(prev_status).upper() == "VACANT":
        vacant_pm_check.append({
            KEY_COL: clean_compare_value(row[KEY_COL]),
            "Change": "Vacant last month",
            "PM Employee Name": clean_compare_value(row.get(EMPLOYEE_NAME_COL, "")),
            "PM Status": prev_status,
            "In HC": "NO - position not in HC",
            "Filled this month": "NO",
        })

vacant_pm_check_df = pd.DataFrame(vacant_pm_check, columns=[
    KEY_COL, "Change", "PM Employee ID", "PM Employee Name", "PM Status", "In HC",
    "HC Employee ID", "HC Employee Name", "HC Status", "Filled this month",
])
for _c in ["PM Employee ID", "HC Employee ID"]:
    vacant_pm_check_df[_c] = clean_position_id_series(vacant_pm_check_df[_c])
_vac = vacant_pm_check_df["Change"].eq("Vacant last month")
print(f"Positions vacant last month: {int(_vac.sum())} "
      f"(filled this month: {int((_vac & vacant_pm_check_df['Filled this month'].eq('YES')).sum())})")
print(f"Positions with a different employee this month: {int((~_vac).sum())}")

print(f"Positions marked '{ONBOARDED_COMMENT}' (vacant -> occupied): {onboarded_count}")
if old_emp_ref_col is not None:
    print(f"'{old_emp_ref_col}' was blank on a vacant position - set to last month's "
          f"Employee Name: {old_emp_from_prev}")


# ============================================================
# 9A.0 UPDATE APPIAN POSITION ID FROM NEW_MIGRATIONS
#
# ONLY IF POSITION ID IS BLANK
# ============================================================

new_migrations_df[FRC_COL] = clean_frc_series(new_migrations_df[FRC_COL])
appian_df[FRC_COL] = clean_frc_series(appian_df[FRC_COL])

appian_df[POSITION_ID_COL] = clean_position_id_series(appian_df[POSITION_ID_COL])
new_migrations_df[POSITION_ID_COL] = clean_position_id_series(
    new_migrations_df[POSITION_ID_COL]
)

# Lookup table: where duplicate FRC Codes exist in New_Migrations,
# the first Position ID is used.
migration_lookup = (
    new_migrations_df
    .dropna(subset=[POSITION_ID_COL])
    .drop_duplicates(subset=[FRC_COL], keep="first")
    .set_index(FRC_COL)[POSITION_ID_COL]
)

blank_position = appian_df[POSITION_ID_COL].isna()
before_blank = blank_position.sum()

appian_df.loc[blank_position, POSITION_ID_COL] = (
    appian_df.loc[blank_position, FRC_COL].map(migration_lookup)
)

after_blank = appian_df[POSITION_ID_COL].isna().sum()

# How each Appian row is matched to a position (shown on the Appian sheets)
appian_match_how = pd.Series("", index=appian_df.index, dtype=object)
appian_match_how[~blank_position] = "Position ID"
appian_match_how[blank_position & appian_df[POSITION_ID_COL].notna()] = "New_Migrations (FRC Code)"

print(f"Position ID blanks before update : {before_blank}")
print(f"Position ID blanks after update  : {after_blank}")
print(f"Rows updated from New_Migrations : {before_blank - after_blank}")

matches = appian_df[FRC_COL].isin(new_migrations_df[FRC_COL]).sum()
print(f"Matching FRC Codes found: {matches}")


# ============================================================
# 9A.1 APPIAN DERIVED LOOKUP KEY
#
# If Position ID is blank AND Role Type contains Replacement,
# use Existing Position ID. Then the FRC Code: the one position in
# this month's HC with that FRC Code (first, if APPIAN_FRC_FIRST),
# else the one position in the Reference Data with it.
# ============================================================

APPIAN_KEY_COL = "Position ID"
APPIAN_EXISTING_POS_COL = "Existing Position ID"
ROLE_TYPE_COL = "Role Type"
APPIAN_LOOKUP_KEY_COL = "APPIAN_LOOKUP_KEY"

appian_df[APPIAN_KEY_COL] = clean_position_id_series(appian_df[APPIAN_KEY_COL])
appian_df[APPIAN_EXISTING_POS_COL] = clean_position_id_series(
    appian_df[APPIAN_EXISTING_POS_COL]
)

role_type_clean = clean_text_series(appian_df[ROLE_TYPE_COL], lower=True)

appian_df[APPIAN_LOOKUP_KEY_COL] = appian_df[APPIAN_KEY_COL]

replacement_mask = (
    appian_df[APPIAN_KEY_COL].isna()
    & role_type_clean.str.contains("replacement", na=False)
)
appian_df.loc[replacement_mask, APPIAN_LOOKUP_KEY_COL] = (
    appian_df.loc[replacement_mask, APPIAN_EXISTING_POS_COL]
)
appian_match_how[replacement_mask & appian_df[APPIAN_LOOKUP_KEY_COL].notna()] = (
    "Existing Position ID (Replacement)"
)

# ------------------------------------------------------------
# FRC CODE MATCH
# An Appian row goes to the one position in this month's HC that
# carries its FRC Code (its FRC Code in this month's HC, else - blank
# in HC - the one kept in the Reference; positions no longer in the HC
# are left out, so an old FRC Code kept there does not get in the way).
#   APPIAN_FRC_FIRST = True : even when the Position ID / Existing
#                             Position ID points to another position
#   APPIAN_FRC_FIRST = False: only when there is no key, or the key is
#                             not in this month's HC (and no other Appian
#                             row matches that position on its own key)
# Still no position in the Reference Data -> the one position there
# with that FRC Code that is no longer in the HC.
# ------------------------------------------------------------
_ref_frc_col = find_column_loose(updated_ref_df, [FRC_COL])
_hc_frc_col = hc_frc_col if hc_frc_col in hc_df.columns else find_column_loose(hc_df, [FRC_COL])
pos_frc_ref = (
    dict(zip(updated_ref_df[KEY_COL], clean_frc_series(updated_ref_df[_ref_frc_col])))
    if _ref_frc_col is not None else {}
)
pos_frc_hc = (
    {k: f for k, f in zip(hc_df[KEY_COL], clean_frc_series(hc_df[_hc_frc_col]))
     if pd.notna(k) and f}
    if _hc_frc_col is not None else {}
)
pos_frc = {**{k: f for k, f in pos_frc_ref.items() if f}, **pos_frc_hc}  # HC value first
_hc_frc_live = {k: f for k, f in pos_frc_hc.items() if k in hc_keys}
_kept_frc_live = {k: f for k, f in pos_frc_ref.items()
                  if f and k in hc_keys and k not in _hc_frc_live}
_n_hc = pd.Series(list(_hc_frc_live.values()), dtype=object).value_counts().to_dict()
_n_kept = pd.Series(list(_kept_frc_live.values()), dtype=object).value_counts().to_dict()
ref_frc_count = {**_n_kept, **_n_hc}  # positions in this month's HC per FRC Code
ref_frc_to_key = {f: k for k, f in _kept_frc_live.items() if f not in _n_hc and _n_kept[f] == 1}
ref_frc_to_key.update({f: k for k, f in _hc_frc_live.items() if _n_hc[f] == 1})
# Last resort: the one position in the Reference Data with the FRC Code,
# when it is no longer in this month's HC
_n_all = pd.Series(list(pos_frc.values()), dtype=object).value_counts().to_dict()
ref_frc_to_old_key = {f: k for k, f in pos_frc.items() if _n_all[f] == 1 and k not in hc_keys}

_key = appian_df[APPIAN_LOOKUP_KEY_COL].copy()
_had_key = _key.notna()
_key_live = _key.isin(hc_keys)
appian_direct_keys = set(_key[_key_live])
_frc_key = appian_df[FRC_COL].map(ref_frc_to_key)
if APPIAN_FRC_FIRST:
    frc_match = _frc_key.notna() & (_frc_key != _key)
else:
    frc_match = ~_key_live & _frc_key.notna() & ~_frc_key.isin(appian_direct_keys)
_id_name = pd.Series(
    np.where(replacement_mask, "Existing Position ID",
             np.where(appian_match_how.eq("New_Migrations (FRC Code)"),
                      "New_Migrations Position ID", "Appian Position ID")),
    index=appian_df.index,
)
for _i in appian_df.index[frc_match]:
    if not _had_key[_i]:
        appian_match_how[_i] = "FRC Code (no Position ID in Appian)"
    elif _key_live[_i]:
        appian_match_how[_i] = (f"FRC Code ({_id_name[_i]} {clean_compare_value(_key[_i])} "
                                "is another position)")
    else:
        appian_match_how[_i] = f"FRC Code ({_id_name[_i]} not in this month's HC)"
appian_df.loc[frc_match, APPIAN_LOOKUP_KEY_COL] = _frc_key[frc_match]

# ------------------------------------------------------------
# REPLACEMENT ROLES - FRC Code on the replaced position AND the new one
# The position being replaced (Existing Position ID) is never the
# target of a Replacement row. When the FRC Code is on more than one
# position in this month's HC and, leaving out the Existing Position ID,
# exactly ONE position with that FRC Code remains, the Appian row goes
# to that position - also when the Appian Position ID is the replaced
# position (e.g. Position ID = Existing Position ID = 1767762, FRC Code
# also on 53522254 -> 53522254).
# ------------------------------------------------------------
_frc_positions = {}
for _k, _f in {**_kept_frc_live, **_hc_frc_live}.items():
    _frc_positions.setdefault(_f, []).append(_k)
_is_repl = role_type_clean.str.contains("replacement", na=False)
_cur_key = appian_df[APPIAN_LOOKUP_KEY_COL]
_exist = appian_df[APPIAN_EXISTING_POS_COL]
repl_frc_match = pd.Series(False, index=appian_df.index)
for _i in appian_df.index[_is_repl & _exist.notna()]:
    _f = appian_df.at[_i, FRC_COL]
    _cands = [k for k in _frc_positions.get(_f, []) if k != _exist[_i]]
    if not _f or len(_frc_positions.get(_f, [])) < 2 or len(_cands) != 1:
        continue
    _k = _cur_key[_i]
    # Only when the current key is blank, the replaced position itself,
    # or not a position in this month's HC
    if pd.notna(_k) and _k != _exist[_i] and _k in hc_keys:
        continue
    if _k == _cands[0]:
        continue
    appian_df.at[_i, APPIAN_LOOKUP_KEY_COL] = _cands[0]
    appian_match_how[_i] = (f"FRC Code (Replacement - Existing Position ID "
                            f"{clean_compare_value(_exist[_i])} is the position being replaced)")
    repl_frc_match[_i] = True
print(f"Replacement rows moved from the replaced position to the other position with "
      f"their FRC Code: {int(repl_frc_match.sum())}")

_frc_old_key = appian_df[FRC_COL].map(ref_frc_to_old_key)
frc_match_old = (~appian_df[APPIAN_LOOKUP_KEY_COL].isin(set(updated_ref_df[KEY_COL].dropna()))
                 & _frc_old_key.notna())
appian_df.loc[frc_match_old, APPIAN_LOOKUP_KEY_COL] = _frc_old_key[frc_match_old]
appian_match_how[frc_match_old] = "FRC Code (position no longer in this month's HC)"
print(f"Appian rows matched on FRC Code: {int(frc_match.sum())} (of which the Position ID / "
      f"Existing Position ID was another position: {int((frc_match & _key_live).sum())}); "
      f"to a position no longer in this month's HC: {int(frc_match_old.sum())}")


# ============================================================
# 9A.2 UPDATE REFERENCE FROM APPIAN
#
# A separate lookup table is used so that appian_df keeps every
# row for the FRC reconciliation in section 12A.
# Each field on the APPIAN_CONFIG sheet is matched to the Reference
# and Appian columns ignoring case, spaces, "_" and "-" ("coo status"
# = "COO Status", "Sub-Function Head Status" = "Sub Function Head
# Status"). When the Appian column has another name, put it in an
# "Appian Field" column on APPIAN_CONFIG, next to the field.
# Result per field -> "Appian field check" sheet, values changed ->
# "Appian changes", Appian rows not used -> "Appian not matched".
# ============================================================

appian_primary_key, _ = get_appian_config(appian_config_df)
appian_field_map = get_appian_field_map(appian_config_df, appian_df.columns)

# One Appian row per position. More than one row for the same position
# -> the row whose FRC Code is the position's own FRC Code, else the
# first (the others are listed on "Appian not matched").
_cand = appian_df.dropna(subset=[APPIAN_LOOKUP_KEY_COL])
_own_frc = _cand[FRC_COL].ne("") & _cand[FRC_COL].eq(
    _cand[APPIAN_LOOKUP_KEY_COL].map(pos_frc)
)
_cand = pd.concat([_cand[_own_frc], _cand[~_own_frc]])
_dupe = _cand[APPIAN_LOOKUP_KEY_COL].duplicated(keep="first")
if _dupe.any():
    print(f"WARNING: {int(_dupe.sum())} more Appian row(s) for a position that already "
          "has one - the row with the position's own FRC Code is used, else the first "
          "(see 'Appian not matched')")
appian_lookup_df = _cand[~_dupe].sort_index()
# Position -> how its Appian row was found
appian_how_by_key = dict(zip(
    appian_lookup_df[APPIAN_LOOKUP_KEY_COL], appian_match_how[appian_lookup_df.index]
))

updated_ref_df = updated_ref_df.set_index(KEY_COL)
appian_indexed = appian_lookup_df.set_index(APPIAN_LOOKUP_KEY_COL)

appian_common_keys = (
    set(updated_ref_df.index.dropna()) & set(appian_indexed.index.dropna())
)

print(f"Appian Position IDs matched to Reference: {len(appian_common_keys)}")

# ------------------------------------------------------------
# APPIAN_CONFIG field -> Reference column + Appian column
# ------------------------------------------------------------
APPIAN_MATCH_ONLY = [  # identify the Appian row - not copied
    appian_primary_key, APPIAN_KEY_COL, APPIAN_EXISTING_POS_COL,
    APPIAN_LOOKUP_KEY_COL, KEY_COL, FRC_COL,
]
APPIAN_LATER_RULES = {  # fields a later rule also sets
    "STATUS_APPROVAL": "Recalculated in 9D from Sub Function Head / COO / OPCO Status",
    "OPCO Status": "Set to COMPLETED in 9C when the FRC Code ends in _OLD",
    "Role Movement": "Filled in 9B when blank (NEW/BTO, NEW/MIGRATIONS FRC Codes)",
    COMMENTS_RD_COL: "Also set by the Comments_RD rules (9D.1, filled positions, "
                     "Sub Function Head / DEMISE)",
    "HIRING_FLG": "Also set by the hiring flag rules (9E / 9E.1)",
    "HIRING AGAINST PHYSICAL_RD": "Also set by the hiring flag rules (9E), cleared for "
                                  "filled positions",
    "JOINERS": "Also set by the Sub Function Head rule (9E), cleared for filled positions (9D.2)",
    "Leaver": "Cleared for vacant positions (9F), set by the Sub Function Head / DEMISE rule",
    "LWD": "Set from MR_Leavers_CM (9G)",
    "NEW_POSITION_FLAG": "Set to DEMISE by the DEMISE rule (9E)",
}
_match_only = {loose_name(n) for n in APPIAN_MATCH_ONLY}

appian_field_check = []   # "Appian field check" sheet
appian_update_pairs = []  # (Reference column, Appian column)
_ref_used = {}
for _field, _appian_name in appian_field_map:
    _ref_col = find_column_loose(updated_ref_df, [_field])
    _app_col = find_column_loose(appian_indexed, [n for n in (_appian_name, _field) if n])
    if _ref_col is None and loose_name(_field) in _match_only:
        _result = "Matching key only - not a Reference Data column"
    elif _ref_col is None:
        _result = f"NOT UPDATED - no column like '{_field}' in the Reference Data"
    elif is_protected(_ref_col):
        _result = "NOT UPDATED - never updated (DO_NOT_UPDATE_FIELDS, e.g. LV 2027)"
    elif _app_col is None:
        _result = f"NOT UPDATED - no column like '{_appian_name or _field}' in the Appian extract"
    elif _ref_col in _ref_used:
        _result = f"NOT UPDATED - same Reference column as '{_ref_used[_ref_col]}' (listed twice)"
    else:
        _result = "Updated from Appian"
        _ref_used[_ref_col] = _field
        appian_update_pairs.append((_ref_col, _app_col))
    appian_field_check.append({
        "APPIAN_CONFIG field": _field,
        "Appian Field (if given)": _appian_name or "",
        "Reference Data column": _ref_col or "",
        "Appian column": _app_col or "",
        "Result": _result,
    })

# Columns in both files that are not on APPIAN_CONFIG (never updated
# from Appian) - listed so a missing field is easy to spot
_listed = {loose_name(f) for f, _ in appian_field_map}
_app_used = {a for _, a in appian_update_pairs}
# APPIAN_NEW_POSITION_FIELDS (section 1) -> copied to NEW positions
# whose FRC Code matches their Appian row. Fields also on APPIAN_CONFIG
# are already copied to every position above.
appian_new_only_pairs = []  # (Reference column, Appian column) - new positions only
NEW_ONLY_RESULT = ("Not on APPIAN_CONFIG - updated for NEW positions only "
                   "(APPIAN_NEW_POSITION_FIELDS, FRC Code matches Appian)")
_new_only_used = set()
for _field in APPIAN_NEW_POSITION_FIELDS:
    _r = find_column_loose(updated_ref_df, [_field])
    _a = find_column_loose(appian_indexed, [_field])
    if _r is not None and _r in _ref_used:
        continue  # on APPIAN_CONFIG - already copied for every position
    if _r is None or _a is None or is_protected(_r) or _r in _new_only_used:
        _why = ("never updated (DO_NOT_UPDATE_FIELDS)" if _r is not None and is_protected(_r)
                else "listed twice" if _r in _new_only_used
                else f"no column like '{_field}' in the "
                     + ("Reference Data" if _r is None else "Appian extract"))
        print(f"WARNING: APPIAN_NEW_POSITION_FIELDS '{_field}' NOT UPDATED - {_why}")
        appian_field_check.append({
            "APPIAN_CONFIG field": "", "Appian Field (if given)": "",
            "Reference Data column": _r or "", "Appian column": _a or "",
            "Result": f"NOT UPDATED (APPIAN_NEW_POSITION_FIELDS '{_field}') - {_why}",
        })
        continue
    _new_only_used.add(_r)
    appian_new_only_pairs.append((_r, _a))

appian_not_listed = []
for _a in appian_indexed.columns:
    if _a in _app_used or loose_name(_a) in _listed or loose_name(_a) in _match_only:
        continue
    _r = find_column_loose(updated_ref_df, [_a])
    if _r is None or _r in _ref_used or is_protected(_r):
        continue
    _new_only = _r in _new_only_used
    if not _new_only:
        appian_not_listed.append(_a)
    appian_field_check.append({
        "APPIAN_CONFIG field": "",
        "Appian Field (if given)": "",
        "Reference Data column": _r,
        "Appian column": _a,
        "Result": NEW_ONLY_RESULT if _new_only else
                  "Not on APPIAN_CONFIG - not updated from Appian "
                  "(add it to APPIAN_CONFIG if it should be)",
    })

# Object columns, so text can go into a column that is blank or numeric
# in the Reference (newer pandas versions refuse mixed types otherwise)
for _c, _ in appian_update_pairs + appian_new_only_pairs:
    updated_ref_df[_c] = updated_ref_df[_c].astype(object)

appian_changes = {}  # position -> {"<field>_Pre": ..., "<field>_Post": ...}
appian_stats = {c: {"with_value": 0, "changed": 0, "kept": 0, "later": 0}
                for c, _ in appian_update_pairs}

for pos in appian_common_keys:
    for col, app_col in appian_update_pairs:
        old_val = updated_ref_df.at[pos, col]
        new_val = appian_indexed.at[pos, app_col]
        if clean_compare_value(new_val) != "":
            appian_stats[col]["with_value"] += 1

        if values_differ(old_val, new_val):
            # Position attribute blank in Appian -> Reference value kept
            if (KEEP_VALUE_WHEN_SOURCE_BLANK and keep_when_blank(col)
                    and clean_compare_value(new_val) == ""):
                blanks_kept.append({
                    KEY_COL: clean_compare_value(pos),
                    EMPLOYEE_NAME_COL: (
                        clean_compare_value(updated_ref_df.at[pos, EMPLOYEE_NAME_COL])
                        if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""
                    ),
                    "Field": col,
                    "Value kept": clean_compare_value(old_val),
                    "Blank in": "Appian",
                })
                appian_stats[col]["kept"] += 1
                continue
            _rec = appian_changes.setdefault(pos, {})
            _rec[f"{col}_Pre"] = clean_compare_value(old_val)
            _rec[f"{col}_Post"] = clean_compare_value(new_val)
            updated_ref_df.at[pos, col] = clean_compare_value(new_val)
            appian_stats[col]["changed"] += 1

# ------------------------------------------------------------
# NEW POSITIONS: every other Appian column too
# New position (not in last month's Reference) whose FRC Code is the
# FRC Code on its Appian row -> each column in both files that is not
# on APPIAN_CONFIG is copied as well. Blank Appian values are skipped,
# so the value from HC stays.
# ------------------------------------------------------------
appian_new_stats = {c: {"with_value": 0, "changed": 0} for c, _ in appian_new_only_pairs}
appian_new_frc_keys = set()
if appian_new_only_pairs:
    for pos in appian_common_keys & new_keys:
        _pf = pos_frc.get(pos, "")
        if not _pf or str(appian_indexed.at[pos, FRC_COL]).strip().upper() != _pf:
            continue
        appian_new_frc_keys.add(pos)
        for col, app_col in appian_new_only_pairs:
            old_val = updated_ref_df.at[pos, col]
            new_val = appian_indexed.at[pos, app_col]
            if clean_compare_value(new_val) == "":
                continue
            appian_new_stats[col]["with_value"] += 1
            if values_differ(old_val, new_val):
                _rec = appian_changes.setdefault(pos, {})
                _rec[f"{col}_Pre"] = clean_compare_value(old_val)
                _rec[f"{col}_Post"] = clean_compare_value(new_val)
                updated_ref_df.at[pos, col] = clean_compare_value(new_val)
                appian_new_stats[col]["changed"] += 1
    print(f"New positions with the FRC Code of their Appian row: {len(appian_new_frc_keys)} "
          f"- {len(appian_new_only_pairs)} APPIAN_NEW_POSITION_FIELDS not on APPIAN_CONFIG "
          f"copied to them: " + ", ".join(f"{c} ({s['changed']} changed)"
                                   for c, s in appian_new_stats.items()))

# Values right after the Appian update - compared with the final
# values in 9J to show the ones a later rule changed again
appian_after = updated_ref_df.loc[
    sorted(appian_common_keys, key=str), [c for c, _ in appian_update_pairs]
].copy()

_not_updated = [r for r in appian_field_check if r["Result"].startswith("NOT UPDATED")]
print(f"APPIAN_CONFIG fields: {len(appian_field_map)} listed, {len(appian_update_pairs)} "
      f"updated from Appian, {len(_not_updated)} NOT UPDATED")
for _r in appian_field_check:
    if not _r["APPIAN_CONFIG field"]:
        continue
    if _r["Result"] == "Updated from Appian":
        _st = appian_stats[_r["Reference Data column"]]
        print(f"  {_r['APPIAN_CONFIG field']}: Reference '{_r['Reference Data column']}' <- "
              f"Appian '{_r['Appian column']}' - {_st['changed']} value(s) changed"
              + (f", {_st['kept']} blank in Appian (Reference value kept)" if _st["kept"] else ""))
    else:
        print(f"  {_r['APPIAN_CONFIG field']}: {_r['Result']}")
if _not_updated:
    print(f"WARNING: {len(_not_updated)} APPIAN_CONFIG field(s) NOT UPDATED - "
          "see the 'Appian field check' sheet")
if appian_not_listed:
    print("Note: in both the Appian extract and the Reference Data but not on "
          f"APPIAN_CONFIG (not updated from Appian): {', '.join(appian_not_listed)}")

# ------------------------------------------------------------
# APPIAN ROWS NOT USED -> "Appian not matched" sheet, with the reason
# ------------------------------------------------------------
_key = appian_df[APPIAN_LOOKUP_KEY_COL]
_in_ref = _key.isin(set(updated_ref_df.index.dropna()))
_frc = appian_df[FRC_COL]
_n_frc = _frc.map(ref_frc_count).fillna(0).astype(int)
_why = pd.Series("", index=appian_df.index, dtype=object)
_why[~_in_ref & _frc.eq("")] = (
    "Not found - Position ID blank or not in the Reference Data / HC, and no FRC Code")
_why[~_in_ref & _frc.ne("") & _n_frc.eq(0)] = (
    "Not found - no position with this Position ID in the Reference Data / HC, "
    "and no position with this FRC Code in this month's HC")
_why[~_in_ref & _n_frc.gt(1)] = (
    "FRC Code is on more than one position in this month's HC - "
    "add the FRC Code and Position ID to New_Migrations")
_why[~_in_ref & _n_frc.eq(1)] = (
    "The position with this FRC Code is already matched by another Appian row")
_why[_in_ref & ~appian_df.index.isin(appian_lookup_df.index)] = (
    "Duplicate - another Appian row for this position was used (the one with the "
    "position's own FRC Code, else the first)")
appian_row_reason = _why  # used again for the 'Appian FRC check' sheet (9J)

appian_not_matched_df = appian_df[_why != ""].copy()
appian_not_matched_df.insert(0, "Why not used", _why[_why != ""])
appian_not_matched_df = appian_not_matched_df.rename(
    columns={APPIAN_LOOKUP_KEY_COL: "Key used to match"}
)
appian_not_matched_df["Key used to match"] = [
    int(v) if isinstance(v, str) and v.isdigit() else v
    for v in appian_not_matched_df["Key used to match"]
]
_first = ["Why not used", "Key used to match"]
appian_not_matched_df = appian_not_matched_df[
    _first + [c for c in appian_not_matched_df.columns if c not in _first]
]
print(f"Appian rows not used: {len(appian_not_matched_df)} "
      "(reasons on the 'Appian not matched' sheet)")
for _reason, _n in _why[_why != ""].value_counts().items():
    print(f"  {_n} - {_reason}")

# ------------------------------------------------------------
# FILL BLANK APPIAN FIELDS BY FRC CODE (APPIAN_FILL_BLANKS_BY_FRC)
# Position in this month's HC, its FRC Code is in Appian, and an Appian
# field is still BLANK -> filled from the Appian row with that FRC Code.
# Several Appian rows with that FRC Code -> the one whose Position ID is
# this position, else the value they all agree on (if they disagree the
# field is left blank and listed). Nothing that has a value is changed.
# ------------------------------------------------------------
appian_frc_fill_rows = []
# Position -> where its Appian details came from / why there are none
# (shown in MR_Weekly.xlsx, column MR_WEEKLY_APPIAN_SOURCE_COL)
appian_source = {}


def frc_base(frc):
    # FRC Code without a trailing _OLD (location change) for matching
    return re.sub(r"[\s_\-]*OLD$", "", str(frc).strip().upper())


_app_by_frc, _app_by_base = {}, {}
if FRC_COL in appian_df.columns:
    for _i, _f in appian_df[FRC_COL].items():
        if _f:
            _app_by_frc.setdefault(_f, []).append(_i)
            _app_by_base.setdefault(frc_base(_f), []).append(_i)


def appian_rows_for_frc(frc):
    # Appian rows with this FRC Code; else with the same FRC Code ignoring
    # a trailing _OLD -> (rows, "exact" / "ignoring _OLD")
    if not frc:
        return [], ""
    if frc in _app_by_frc:
        return _app_by_frc[frc], "exact"
    if frc_base(frc) in _app_by_base:
        return _app_by_base[frc_base(frc)], "ignoring _OLD"
    return [], ""


def position_frc(pos):
    # FRC Code of a position: from HC, else the Reference value
    _f = pos_frc.get(pos, "")
    if not _f and FRC_COL in updated_ref_df.columns:
        _f = str(clean_compare_value(updated_ref_df.at[pos, FRC_COL])).strip().upper()
    return _f


_how_by_pos = dict(zip(appian_lookup_df[APPIAN_LOOKUP_KEY_COL],
                       appian_match_how[appian_lookup_df.index]))
for pos in updated_ref_df.index:
    if pd.isna(pos) or pos not in hc_keys:
        continue
    _f = position_frc(pos)
    _rows, _mode = appian_rows_for_frc(_f)
    if pos in appian_common_keys:
        appian_source[pos] = f"Appian row matched ({_how_by_pos.get(pos, 'Position ID')})"
    elif not _f:
        appian_source[pos] = "No FRC Code - no Appian row found"
    elif _rows:
        appian_source[pos] = ("FRC Code in Appian" + (" (ignoring _OLD)" if _mode != "exact" else "")
                              + " - blank fields filled from it")
    else:
        appian_source[pos] = "FRC Code not in Appian - no Appian details"

if APPIAN_FILL_BLANKS_BY_FRC and FRC_COL in appian_df.columns:
    _fill_pairs, _seen_cols = [], set()
    for _c, _a in appian_update_pairs + appian_new_only_pairs:
        if _c not in _seen_cols and not is_protected(_c):
            _seen_cols.add(_c)
            _fill_pairs.append((_c, _a))
    _pos_id = (appian_df[POSITION_ID_COL] if POSITION_ID_COL in appian_df.columns
               else pd.Series(np.nan, index=appian_df.index))
    _filled_n, _ambig_n = 0, 0
    for pos in updated_ref_df.index:
        if pd.isna(pos) or pos not in hc_keys:
            continue
        _f = position_frc(pos)
        _rows, _mode = appian_rows_for_frc(_f)
        if not _rows:
            continue
        _own = [i for i in _rows if str(clean_compare_value(_pos_id[i])) == str(clean_compare_value(pos))]
        for col, app_col in _fill_pairs:
            if clean_compare_value(updated_ref_df.at[pos, col]) != "":
                continue  # has a value - never overwritten
            if _own:
                _vals = [appian_df.at[_own[0], app_col]]
            else:
                _vals = [appian_df.at[i, app_col] for i in _rows]
            _vals = [v for v in _vals if clean_compare_value(v) != ""]
            if not _vals:
                continue  # blank in Appian too
            if len({str(clean_compare_value(v)).strip().upper() for v in _vals}) > 1:
                _ambig_n += 1
                appian_frc_fill_rows.append({
                    KEY_COL: pos, "FRC Code": _f, "Field": col, "Value filled": "",
                    "Result": f"Not filled - {len(_rows)} Appian rows with this FRC Code "
                              "have different values"})
                continue
            updated_ref_df.at[pos, col] = clean_compare_value(_vals[0])
            _filled_n += 1
            appian_frc_fill_rows.append({
                KEY_COL: pos, "FRC Code": _f, "Field": col,
                "Value filled": clean_compare_value(_vals[0]),
                "Result": "Filled from Appian (blank before)"})
    print(f"Appian blanks filled by FRC Code: {_filled_n} value(s) filled"
          + (f", {_ambig_n} not filled (Appian rows disagree)" if _ambig_n else "")
          + " (see 'Appian FRC fill' sheet)")
appian_frc_fill_df = pd.DataFrame(
    appian_frc_fill_rows, columns=[KEY_COL, "FRC Code", "Field", "Value filled", "Result"])
if len(appian_frc_fill_df) and EMPLOYEE_NAME_COL in updated_ref_df.columns:
    appian_frc_fill_df.insert(1, EMPLOYEE_NAME_COL,
                              appian_frc_fill_df[KEY_COL].map(updated_ref_df[EMPLOYEE_NAME_COL]))

updated_ref_df = updated_ref_df.reset_index()

blanks_kept_df = pd.DataFrame(
    blanks_kept, columns=[KEY_COL, EMPLOYEE_NAME_COL, "Field", "Value kept", "Blank in"]
)
print(f"Position attributes blank in HC / Appian, Reference value kept: "
      f"{len(blanks_kept_df)} (see 'Blank values kept' sheet)")

# Add back rows with a blank Position Number
updated_ref_df = pd.concat(
    [updated_ref_df, ref_blank_key_rows], ignore_index=True
)

if DROP_REMOVED_POSITIONS:
    updated_ref_df = updated_ref_df[
        ~updated_ref_df[KEY_COL].isin(removed_keys)
    ].reset_index(drop=True)
    print(f"Removed positions dropped from Reference: {len(removed_keys)}")


# ============================================================
# 9A.3 POSITION DEFAULTS (new AND existing positions)
#
# New positions (not in last month's Reference):
#   TEAM_RD    = NEW_POSITION_TEAM_RD ("MR")
#   MR_LEAD    = MR_LEAD of the first record in last month's Reference
#                with the same Functional Manager
#   Sub Team   = Sub Team of that first record
#   Regional RD= Regional RD of that first record
#   OLD_EMP_RD = the Appian Resource Name (the person who held the role
#                before - e.g. the hiring location changed), else
#                NEW_POSITION_OLD_EMP ("NEW POSITION") - also for an
#                existing position with NEW_POSITION_FLAG = YES whose
#                OLD_EMP_RD is still blank (or "NEW POSITION")
# Only BLANK fields are filled - a value (name) already there is never
# overwritten, for new and existing positions.
# Existing positions in this month's HC: TEAM_RD -> "MR"; MR_LEAD, Sub Team, Regional RD ->
# from the Functional Manager in the same way. OLD_EMP_RD of existing
# positions follows the rule in section 9; still blank after that -> the
# Resource Name (Appian row, Reference, or Appian rows with the FRC Code).
# "First record" = first row (sheet order) with a value in that field.
# Functional Manager = "Functional Manager Position Level Employee Name"
# (FUNCTIONAL_MANAGER_COL, section 2), matched ignoring case and extra
# spaces. No record with that manager -> the manager's own row (Employee
# Name = the manager's name).
# Every new position, and every existing position with a blank field,
# is listed on the "Position defaults" sheet.
# ============================================================

new_defaults_rows = []
_np_mask = updated_ref_df[KEY_COL].isin(new_keys)

# Resource Name of the position: its matched Appian row first, else the
# Reference's own Resource Name column
_res_app_col = find_column_loose(appian_indexed, RESOURCE_NAME_CANDIDATES)
_res_ref_col = find_column_loose(updated_ref_df, RESOURCE_NAME_CANDIDATES)
if _res_app_col is None and _res_ref_col is None:
    print("Note: no 'Resource Name' column in Appian or the Reference - new positions "
          f"get {OLD_EMP_RD_COL} = {NEW_POSITION_OLD_EMP}.")


def _real_name(val):
    v = clean_compare_value(val) if val is not None else ""
    if v == "" or is_vacant(v) or str(v).strip().upper() in ("TBD", "NA", "N/A", "-", "NEW POSITION"):
        return ""
    return v


# FRC Code -> Resource Names on every Appian row with that FRC Code
_res_by_frc = {}
if _res_app_col is not None:
    _app_res_col = find_column_loose(appian_df, [_res_app_col])
    for _f, _v in zip(appian_df[FRC_COL], appian_df[_app_res_col]):
        _n = _real_name(_v)
        if _f and _n:
            _res_by_frc.setdefault(_f, [])
            if _n not in _res_by_frc[_f]:
                _res_by_frc[_f].append(_n)
    print(f"Resource Name read from Appian column '{_res_app_col}'")


def resource_name_for(idx):
    # -> (name, where it came from) or ("", why there is none)
    pos = updated_ref_df.at[idx, KEY_COL]
    matched = _res_app_col is not None and pos in appian_indexed.index
    if matched:
        n = _real_name(appian_indexed.at[pos, _res_app_col])
        if n:
            return n, "Appian Resource Name"
    if _res_ref_col is not None:
        n = _real_name(updated_ref_df.at[idx, _res_ref_col])
        if n:
            return n, "Resource Name in the Reference"
    frc = str(pos_frc.get(pos, "")).strip().upper()
    names = _res_by_frc.get(frc, [])
    if len(names) == 1:
        return names[0], f"Appian Resource Name of the row with FRC Code {frc}"
    if len(names) > 1:
        return "", (f"Appian rows with FRC Code {frc} have different Resource Names "
                    f"({' / '.join(names)})")
    if _res_app_col is None:
        return "", "no Resource Name column in Appian"
    if not matched and not frc:
        return "", "no Appian row matched and no FRC Code on the position"
    if not matched:
        return "", f"no Appian row matched, none with FRC Code {frc} has a Resource Name"
    return "", "Resource Name blank in Appian"

_ex_mask = updated_ref_df[KEY_COL].isin(hc_keys) & ~_np_mask
# A position created earlier (already in last month's Reference) but with
# NEW_POSITION_FLAG = YES is also a new position for OLD_EMP_RD: blank ->
# "NEW POSITION" (after the section 9 rule, so an employee name comes first)
_flag_new = (
    clean_text_series(updated_ref_df[new_flag_col]).isin(["YES", str(NEW_POSITION_FLAG_VALUE).strip().upper()])
    if new_flag_col is not None else pd.Series(False, index=updated_ref_df.index)
)


def _ref_col(cands):
    c = find_column_loose(updated_ref_df, cands)
    return None if c is None or is_protected(c) else c


team_col = _ref_col(TEAM_RD_CANDIDATES)
mr_lead_col = _ref_col(MR_LEAD_CANDIDATES)
sub_team_col = _ref_col(SUB_TEAM_CANDIDATES)
region_col = _ref_col(REGIONAL_RD_CANDIDATES)
old_emp_col = _ref_col(OLD_EMP_RD_CANDIDATES)
for _label, _c in (("TEAM_RD", team_col), ("MR_LEAD", mr_lead_col), ("Sub Team", sub_team_col),
                   ("Regional RD", region_col), (OLD_EMP_RD_COL, old_emp_col)):
    if _c is None:
        print(f"Note: no '{_label}' column in the Reference - not set for new positions.")

# Functional Manager key: (column in the row, matching column on the manager's own row)
fm_key_col = fm_own_col = None
for _fm, _own in FM_KEY_CANDIDATES:
    _a = find_column_loose(updated_ref_df, [_fm])
    _b = find_column_loose(ref_df, [_own])
    if _a is not None and _a in ref_df.columns:
        fm_key_col, fm_own_col = _a, _b
        break
if fm_key_col is None:
    fm_key_col = find_functional_manager_col(updated_ref_df)
    fm_own_col = find_column_loose(ref_df, [EMPLOYEE_NAME_COL])
    if fm_key_col is not None and fm_key_col not in ref_df.columns:
        fm_key_col = None


def _fm_key(v):
    v = clean_compare_value(v)
    if v == "" or is_vacant(v):
        return ""
    s = str(v).strip()
    s = s.lstrip("0") or s if s.isdigit() else normalise_text(s)
    return s


# Lookup from last month's Reference: manager -> first value per field,
# and manager's own row -> value per field
_lookup_fields = [c for c in (mr_lead_col, sub_team_col, region_col) if c is not None]
fm_first = {}   # (manager key, field) -> value
fm_own = {}     # (manager key, field) -> value
if fm_key_col is not None and _lookup_fields:
    for _, _row in ref_df.iterrows():
        _mk = _fm_key(_row[fm_key_col])
        _ok = _fm_key(_row[fm_own_col]) if fm_own_col is not None else ""
        for _c in _lookup_fields:
            if _c not in ref_df.columns:
                continue
            _v = clean_compare_value(_row[_c])
            if _v == "":
                continue
            if _mk:
                fm_first.setdefault((_mk, _c), _v)
            if _ok:
                fm_own.setdefault((_ok, _c), _v)
    print(f"Position defaults: Functional Manager matched on '{fm_key_col}'")
elif _lookup_fields:
    print("Note: no Functional Manager column in both the Reference and this month's data - "
          "MR_LEAD / Sub Team / Regional RD not set for new positions.")

for _idx in updated_ref_df.index[_np_mask | _ex_mask]:
    _is_new = bool(_np_mask[_idx])
    _row = {
        KEY_COL: updated_ref_df.at[_idx, KEY_COL],
        "Position": "New" if _is_new else "Existing",
        EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                            if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
        "Functional Manager": (clean_compare_value(updated_ref_df.at[_idx, fm_key_col])
                               if fm_key_col is not None else ""),
    }
    _mk = _fm_key(updated_ref_df.at[_idx, fm_key_col]) if fm_key_col is not None else ""
    _sources = []
    _touched = False  # existing position: listed only if a field was blank
    for _label, _c, _val in (("TEAM_RD", team_col, NEW_POSITION_TEAM_RD),
                             (OLD_EMP_RD_COL, old_emp_col, NEW_POSITION_OLD_EMP)):
        if _c is None:
            continue
        _pre = clean_compare_value(updated_ref_df.at[_idx, _c])
        _row[f"{_label}_Pre"] = _pre
        _row[f"{_label}_Post"] = _pre
        _is_old_emp = _label == OLD_EMP_RD_COL
        # OLD_EMP_RD "NEW POSITION" (e.g. from last month) is a placeholder,
        # not a name - it may still be replaced by the Resource Name
        _placeholder = (_is_old_emp and normalise_text(_pre) in
                        (normalise_text(NEW_POSITION_OLD_EMP), "vacant", "unspecified", "tbd"))
        if _pre != "" and not _placeholder:
            continue  # a value is never overwritten
        _existing_old_emp = _is_old_emp and not _is_new and not _flag_new[_idx]
        if _existing_old_emp and _pre != "":
            continue  # existing position: a value (even VACANT) is kept
        if _existing_old_emp:
            # Existing position, OLD_EMP_RD still blank after section 9 ->
            # Resource Name; nothing found -> left blank
            _res, _why = resource_name_for(_idx)
            if not _res:
                _sources.append(f"{OLD_EMP_RD_COL}: left blank - {_why}")
                _touched = True
                continue
            _val = _res
            _sources.append(f"{OLD_EMP_RD_COL}: {_why}")
        elif _is_old_emp:
            # The person who held the role before (Appian Resource Name -
            # e.g. the hiring location changed), else "NEW POSITION"
            _res, _why = resource_name_for(_idx)
            if _res:
                _val = _res
                _sources.append(f"{OLD_EMP_RD_COL}: {_why}")
            elif _placeholder:
                _sources.append(f"{OLD_EMP_RD_COL}: kept '{_pre}' - {_why}")
                _touched = True
                continue
            else:
                _sources.append(f"{OLD_EMP_RD_COL}: {NEW_POSITION_OLD_EMP} - {_why}")
        _row[f"{_label}_Post"] = _val
        updated_ref_df.at[_idx, _c] = _val
        _touched = True
    for _label, _c in (("MR_LEAD", mr_lead_col), ("Sub Team", sub_team_col),
                       ("Regional RD", region_col)):
        if _c is None:
            continue
        _pre = clean_compare_value(updated_ref_df.at[_idx, _c])
        if _pre != "":
            _row[f"{_label}_Pre"] = _row[f"{_label}_Post"] = _pre
            continue  # a value is never overwritten
        _touched = True
        _val, _src = None, ""
        if _mk and (_mk, _c) in fm_first:
            _val, _src = fm_first[(_mk, _c)], "same Functional Manager"
        elif _mk and (_mk, _c) in fm_own:
            _val, _src = fm_own[(_mk, _c)], "Functional Manager's own row"
        _row[f"{_label}_Pre"] = _pre
        _row[f"{_label}_Post"] = _pre if _val is None else _val
        if _val is not None:
            updated_ref_df.at[_idx, _c] = _val
            _sources.append(f"{_label}: {_src}")
        else:
            _sources.append(f"{_label}: NOT FOUND (no record for this Functional Manager "
                            "in last month's Reference)" if _mk else
                            f"{_label}: NOT FOUND (Functional Manager blank)")
    _row["Source"] = "; ".join(_sources)
    if _is_new or _touched:
        new_defaults_rows.append(_row)

new_defaults_df = pd.DataFrame(new_defaults_rows)
if len(new_defaults_df):
    _nf = new_defaults_df["Source"].str.contains("NOT FOUND")
    _new = new_defaults_df["Position"].eq("New")
    print(f"Position defaults: {int(_new.sum())} new position(s) - TEAM_RD = "
          f"{NEW_POSITION_TEAM_RD}, {OLD_EMP_RD_COL} = {NEW_POSITION_OLD_EMP}; "
          f"{int((~_new).sum())} existing position(s) with a blank TEAM_RD / MR_LEAD / "
          f"Sub Team / Regional RD filled; a value NOT FOUND for {int(_nf.sum())} "
          "(see the 'Position defaults' sheet)")


# ============================================================
# 9B. DERIVE ROLE MOVEMENT
# ============================================================

ROLE_MOVEMENT_COL = "Role Movement"

if FRC_COL in updated_ref_df.columns and ROLE_MOVEMENT_COL in updated_ref_df.columns:
    frc = clean_frc_series(updated_ref_df[FRC_COL])
    role_movement = updated_ref_df[ROLE_MOVEMENT_COL].fillna("").astype(str).str.strip()

    blank_role = role_movement.eq("")

    updated_ref_df.loc[
        blank_role & frc.str.startswith("NEW/BTO"), ROLE_MOVEMENT_COL
    ] = "NEW BTO ROLE"

    updated_ref_df.loc[
        blank_role & frc.str.startswith("NEW/MIGRATIONS"), ROLE_MOVEMENT_COL
    ] = "NEW MIGRATION ROLE"
else:
    print("Role Movement logic skipped because required columns are missing.")


# ============================================================
# 9C. FRC ENDING OLD -> OPCO STATUS COMPLETED
# ============================================================

OPCO_STATUS_COL = "OPCO Status"

if FRC_COL in updated_ref_df.columns and OPCO_STATUS_COL in updated_ref_df.columns:
    frc_clean = clean_frc_series(updated_ref_df[FRC_COL])
    updated_ref_df.loc[frc_clean.str.endswith("_OLD"), OPCO_STATUS_COL] = "COMPLETED"
else:
    print(
        "FRC OLD to OPCO Status logic skipped "
        "because required columns are missing."
    )


# ============================================================
# 9D. DERIVE STATUS_APPROVAL
# ============================================================

SUB_FUNCTION_HEAD_COL = "Sub Function Head Status"
COO_STATUS_COL = "COO Status"
STATUS_APPROVAL_COL = "STATUS_APPROVAL"

if all(
    c in updated_ref_df.columns
    for c in [SUB_FUNCTION_HEAD_COL, COO_STATUS_COL, OPCO_STATUS_COL, STATUS_APPROVAL_COL]
):
    sub_function = clean_text_series(updated_ref_df[SUB_FUNCTION_HEAD_COL], lower=True)
    coo = clean_text_series(updated_ref_df[COO_STATUS_COL], lower=True)
    opco = clean_text_series(updated_ref_df[OPCO_STATUS_COL], lower=True)

    updated_ref_df[STATUS_APPROVAL_COL] = np.select(
        [
            sub_function.isin(["not started", "in progress"]),
            coo.eq("not started"),
            coo.eq("in progress"),
            coo.eq("completed") & opco.eq("completed"),
            coo.eq("completed") & opco.isin(["", "in progress", "not started"]),
        ],
        [
            "AWAITING SUB FUNCTION HEAD APPROVAL",
            "AWAITING COO-BE-LEAD APPROVAL",
            "AWAITING COO-BE-LEAD APPROVAL",
            "OPCO APPROVED",
            "AWAITING APPROVAL FROM OPCO",
        ],
        default="",
    )
else:
    print("STATUS_APPROVAL logic skipped because required columns are missing.")


# ============================================================
# 9D.1 Comments_RD FROM STATUS_APPROVAL
#
# STATUS_APPROVAL = AWAITING COO-BE-LEAD APPROVAL
#                or AWAITING APPROVAL FROM OPCO
#   -> Comments_RD = AWAITING FRC APPROVAL
# ============================================================

AWAITING_FRC_STATUSES = [
    "AWAITING COO-BE-LEAD APPROVAL",
    "AWAITING APPROVAL FROM OPCO",
]
AWAITING_FRC_COMMENT = "AWAITING FRC APPROVAL"

if STATUS_APPROVAL_COL in updated_ref_df.columns:
    awaiting_frc = clean_text_series(updated_ref_df[STATUS_APPROVAL_COL]).isin(
        AWAITING_FRC_STATUSES
    )
    updated_ref_df.loc[awaiting_frc, comments_col] = AWAITING_FRC_COMMENT
    print(
        f"Positions marked '{AWAITING_FRC_COMMENT}' in {comments_col}: "
        f"{awaiting_frc.sum()}"
    )

    # --------------------------------------------------------
    # STATUS_APPROVAL = OPCO APPROVED and Comments_RD blank
    #   -> Comments_RD = RAISE IJP
    # Existing comments are left as they are.
    # --------------------------------------------------------
    opco_approved = clean_text_series(updated_ref_df[STATUS_APPROVAL_COL]).eq(
        "OPCO APPROVED"
    )
    comments_blank = is_blank_series(updated_ref_df[comments_col])
    raise_ijp = opco_approved & comments_blank

    updated_ref_df.loc[raise_ijp, comments_col] = "RAISE IJP"
    print(f"Positions marked 'RAISE IJP' in {comments_col}: {raise_ijp.sum()}")
else:
    print(f"{comments_col} from STATUS_APPROVAL skipped - column missing.")


# ============================================================
# 9D.2 FILLED POSITIONS -> OFFER / CANDIDATE / JOINER FIELDS BLANKED
#
# Vacant in the PM file AND occupied in the current month (same check
# as "Onboarded"):
#   Committed Offer, Candidate Name, Joiner flag, Joiner Month,
#   Comments_RD and Leaver are made blank, and the Status flag is set
#   to PHYSICAL. A change of employee (different Employee ID / name)
#   counts as filled too.
# Runs after the Comments_RD rules (so they end up blank) and before
# HIRING_FLG is derived from the joiner flag (9E).
# Column names are matched ignoring case, spaces, "_" and "-".
# ============================================================

FILLED_CLEAR_FIELDS = {
    "Committed Offer": COMMITTED_OFFER_CANDIDATES,
    "Candidate Name": CANDIDATE_NAME_CANDIDATES,
    "Joiner flag": ["JOINER FLAG", "JOINER_FLG", "JOINERS FLAG", "JOINERS_FLG", "JOINERS", "JOINER"],
    "Joiner Month": JOINER_MONTH_CANDIDATES,
    "Comments_RD": [comments_col],
    "Leaver": LEAVER_CANDIDATES,
}

filled_cleared = []
filled_mask = updated_ref_df[KEY_COL].isin(filled_keys)

for label, candidates in FILLED_CLEAR_FIELDS.items():
    col = (find_column_prefix(updated_ref_df, candidates, "leaver") if label == "Leaver"
           else find_column_loose(updated_ref_df, candidates))
    if col is None:
        print(f"Note: '{label}' column not found - not cleared for filled positions.")
        continue

    had_value = filled_mask & ~is_blank_series(updated_ref_df[col])
    for idx in updated_ref_df.index[had_value]:
        filled_cleared.append({
            KEY_COL: updated_ref_df.at[idx, KEY_COL],
            EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            "Field": col,
            "Pre": clean_compare_value(updated_ref_df.at[idx, col]),
            "Post": "",
        })
    updated_ref_df.loc[filled_mask, col] = None
    print(f"'{col}' blanked for filled positions: {int(had_value.sum())} value(s) cleared")

# Status flag -> PHYSICAL (before the Leaver rule in 9F, so a filled
# position is no longer treated as VACANT)
filled_status_col = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
if filled_status_col is None:
    print("Note: status column not found - not set to "
          f"{FILLED_STATUS_VALUE} for filled positions.")
else:
    to_change = filled_mask & clean_text_series(updated_ref_df[filled_status_col]).ne(FILLED_STATUS_VALUE)
    for idx in updated_ref_df.index[to_change]:
        filled_cleared.append({
            KEY_COL: updated_ref_df.at[idx, KEY_COL],
            EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            "Field": filled_status_col,
            "Pre": clean_compare_value(updated_ref_df.at[idx, filled_status_col]),
            "Post": FILLED_STATUS_VALUE,
        })
    updated_ref_df.loc[filled_mask, filled_status_col] = FILLED_STATUS_VALUE
    print(f"'{filled_status_col}' set to {FILLED_STATUS_VALUE} for filled positions: "
          f"{int(to_change.sum())}")

# Occupied last month, vacant this month -> Status flag VACANT
vacated_mask = updated_ref_df[KEY_COL].isin(vacated_keys)
if filled_status_col is not None:
    to_vacant = vacated_mask & clean_text_series(updated_ref_df[filled_status_col]).ne(VACANT_STATUS_VALUE)
    for idx in updated_ref_df.index[to_vacant]:
        filled_cleared.append({
            KEY_COL: updated_ref_df.at[idx, KEY_COL],
            EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            "Field": filled_status_col,
            "Pre": clean_compare_value(updated_ref_df.at[idx, filled_status_col]),
            "Post": VACANT_STATUS_VALUE,
        })
    updated_ref_df.loc[vacated_mask, filled_status_col] = VACANT_STATUS_VALUE
    print(f"'{filled_status_col}' set to {VACANT_STATUS_VALUE} for positions vacated "
          f"this month: {int(to_vacant.sum())}")

# Occupied last month, vacant this month -> Leaver cleared
vacated_leaver_col = find_column_prefix(updated_ref_df, LEAVER_CANDIDATES, "leaver")
if vacated_leaver_col is None:
    print("Note: no Leaver column found - not cleared for vacated positions.")
else:
    had_leaver = vacated_mask & ~is_blank_series(updated_ref_df[vacated_leaver_col])
    for idx in updated_ref_df.index[had_leaver]:
        filled_cleared.append({
            KEY_COL: updated_ref_df.at[idx, KEY_COL],
            EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            "Field": vacated_leaver_col,
            "Pre": clean_compare_value(updated_ref_df.at[idx, vacated_leaver_col]),
            "Post": "",
        })
    updated_ref_df.loc[vacated_mask, vacated_leaver_col] = None
    print(f"'{vacated_leaver_col}' cleared for positions vacated this month: "
          f"{int(had_leaver.sum())}")

# --------------------------------------------------------
# NEW POSITIONS (and existing positions whose Status flag is blank
# in the PM file) -> Status flag PHYSICAL when the HC shows an
# employee, VACANT when it shows no employee (Vacant / Unspecified,
# or Status = VACANT in HC). Positions not in this month's HC are
# left as they are.
# --------------------------------------------------------
_status_reason = {}  # Position Number -> "New position" / "Status blank in PM"
if filled_status_col is None or EMPLOYEE_NAME_COL not in updated_ref_df.columns:
    print("Note: status / Employee Name column not found - status flag not set "
          "for new positions.")
else:
    hc_vacant_status_keys = set()
    if hc_status_col is not None:
        hc_vacant_status_keys = set(
            hc_indexed.index[clean_text_series(hc_indexed[hc_status_col]).eq("VACANT")]
        )
    status_blank = is_blank_series(updated_ref_df[filled_status_col])
    is_new = updated_ref_df[KEY_COL].isin(new_keys)
    no_employee = (
        updated_ref_df[EMPLOYEE_NAME_COL].apply(is_vacant_or_blank)
        | updated_ref_df[KEY_COL].isin(hc_vacant_status_keys)
    )
    to_set = status_blank & updated_ref_df[KEY_COL].isin(hc_keys)
    for idx in updated_ref_df.index[to_set]:
        new_status = VACANT_STATUS_VALUE if no_employee[idx] else FILLED_STATUS_VALUE
        filled_cleared.append({
            KEY_COL: updated_ref_df.at[idx, KEY_COL],
            EMPLOYEE_NAME_COL: updated_ref_df.at[idx, EMPLOYEE_NAME_COL],
            "Field": filled_status_col,
            "Pre": "",
            "Post": new_status,
        })
        updated_ref_df.at[idx, filled_status_col] = new_status
        _status_reason[updated_ref_df.at[idx, KEY_COL]] = (
            "New position" if is_new[idx] else "Status blank in PM"
        )
    print(f"'{filled_status_col}' set for new positions: {int((to_set & is_new).sum())} "
          f"({int((to_set & is_new & ~no_employee).sum())} {FILLED_STATUS_VALUE}, "
          f"{int((to_set & is_new & no_employee).sum())} {VACANT_STATUS_VALUE}); "
          f"set where blank in PM file: {int((to_set & ~is_new).sum())}")

filled_cleared_df = pd.DataFrame(
    filled_cleared, columns=[KEY_COL, EMPLOYEE_NAME_COL, "Field", "Pre", "Post"]
)


# ============================================================
# 9D.3 Comments_RD = OFFERED -> COMMITTED OFFER = YES
#
# Runs after 9D.2 so a position filled this month (Comments_RD just
# blanked) does not get the flag back. All positions with Committed
# Offer = YES are listed on the "Committed Offers" sheet.
# ============================================================

committed_offer_col = find_column_loose(updated_ref_df, COMMITTED_OFFER_CANDIDATES)
committed_offers_df = pd.DataFrame()

if committed_offer_col is None:
    print("Note: 'Committed Offer' column not found - OFFERED rule skipped.")
else:
    offered = clean_text_series(updated_ref_df[comments_col]).eq(OFFERED_COMMENT)
    _co_blank = is_blank_series(updated_ref_df[committed_offer_col])
    # a value already there (e.g. ADV) is kept - only blanks get YES
    _co_kept = offered & ~_co_blank & clean_text_series(updated_ref_df[committed_offer_col]).ne("YES")
    _co_set = (offered & _co_blank) if COMMITTED_OFFER_KEEP_EXISTING else offered
    newly_set = _co_set & clean_text_series(updated_ref_df[committed_offer_col]).ne("YES")
    updated_ref_df[committed_offer_col] = updated_ref_df[committed_offer_col].astype(object)
    updated_ref_df.loc[_co_set, committed_offer_col] = "YES"
    # existing value (e.g. ADV) -> ADV-YES; already "...-YES" -> left alone
    _co_appended = 0
    if COMMITTED_OFFER_KEEP_EXISTING and COMMITTED_OFFER_APPEND_YES:
        for _i in updated_ref_df.index[_co_kept]:
            _v = str(clean_compare_value(updated_ref_df.at[_i, committed_offer_col])).strip()
            if not _v.upper().replace(" ", "").endswith("-YES"):
                updated_ref_df.at[_i, committed_offer_col] = f"{_v}-YES"
                _co_appended += 1
    print(f"'{committed_offer_col}' set to YES where {comments_col} = {OFFERED_COMMENT}: "
          f"{int(offered.sum())} position(s), {int(newly_set.sum())} newly set"
          + ((f", {_co_appended} existing value(s) given -YES (e.g. ADV -> ADV-YES)"
              if COMMITTED_OFFER_APPEND_YES else
              f", {int(_co_kept.sum())} kept their existing value (e.g. ADV)")
             if COMMITTED_OFFER_KEEP_EXISTING else ""))

    _co_txt = clean_text_series(updated_ref_df[committed_offer_col]).str.replace(" ", "", regex=False)
    has_offer = _co_txt.eq("YES") | _co_txt.str.endswith("-YES")   # YES or e.g. ADV-YES
    offer_cols = [
        (KEY_COL, KEY_COL),
        ("Position Title", find_column_loose(updated_ref_df, ["Position Title", "Job Title"])),
        ("GCB", find_column_loose(updated_ref_df, GCB_CANDIDATES)),
        ("Work Location", find_column_loose(updated_ref_df, WORK_LOCATION_CANDIDATES)),
        ("Functional Manager", find_functional_manager_col(updated_ref_df)),
        (OLD_EMP_RD_COL, find_column_loose(updated_ref_df, OLD_EMP_RD_CANDIDATES)),
        ("Candidate Name", find_column_loose(updated_ref_df, CANDIDATE_NAME_CANDIDATES)),
        ("Joiner Month", find_column_loose(updated_ref_df, JOINER_MONTH_CANDIDATES)),
        ("MR_Lead", find_column_loose(updated_ref_df, MR_LEAD_CANDIDATES)),
        (comments_col, comments_col),
    ]
    committed_offers_df = pd.DataFrame({
        label: (updated_ref_df.loc[has_offer, col].values if col is not None else "")
        for label, col in offer_cols
    })
    committed_offers_df["Set this run"] = np.where(newly_set[has_offer].values, "YES", "")
    missing_cols = [label for label, col in offer_cols if col is None]
    if missing_cols:
        print(f"Note: column(s) not found for the Committed Offers sheet: {', '.join(missing_cols)}")
    print(f"Committed Offers sheet: {len(committed_offers_df)} position(s)")


# ============================================================
# 9D.4 OPCO APPROVED -> BLANK FIELDS FILLED (nothing overwritten)
#
# STATUS_APPROVAL = OPCO APPROVED and the field is blank - ONLY the
# fields in OPCO_DEFAULT_FIELDS (section 2; now LV-2027 and JN-2027):
#   Candidate Name -> TBD                                  (if listed)
#   IJP Req ID     -> TBD                                  (if listed)
#   Joiner Month   -> Exit Date + 60 days, blank if no Exit Date (if listed)
#   LV-2027        -> YES, NOT for a vacant position (Status = VACANT or
#                     no employee - a vacant position is never a leaver);
#                     allowed even though LV 2027 is in
#                     DO_NOT_UPDATE_FIELDS; 9I keeps these YES values
#   JN-2027        -> YES
# Positions filled this month (vacant -> occupied, 9D.2) are skipped.
# Runs after 9D.2 / 9D.3 so the filled-position blanking comes first.
# ============================================================

opco_rows = []
opco_protected_set = set()   # (position, column) set here - kept by 9I
if STATUS_APPROVAL_COL not in updated_ref_df.columns:
    print("OPCO approved rule skipped - no STATUS_APPROVAL column.")
else:
    _opco = (clean_text_series(updated_ref_df[STATUS_APPROVAL_COL]).eq("OPCO APPROVED")
             & ~updated_ref_df[KEY_COL].isin(filled_keys))
    _cand_col = find_column_loose(updated_ref_df, CANDIDATE_NAME_CANDIDATES)
    _ijp_col = find_column_loose(updated_ref_df, IJP_REQ_ID_CANDIDATES)
    _jm_col = find_column_loose(updated_ref_df, JOINER_MONTH_CANDIDATES)
    _exit_col = find_column_loose(updated_ref_df, EXIT_DATE_CANDIDATES)
    _lv_col = find_column_loose(updated_ref_df, LV_2027_CANDIDATES)
    _jn_col = find_column_loose(updated_ref_df, JN_2027_CANDIDATES)
    _spec = [("Candidate Name", _cand_col), ("IJP Req ID", _ijp_col), ("Joiner Month", _jm_col),
             ("LV-2027", _lv_col), ("JN-2027", _jn_col)]
    # Only the fields switched on in OPCO_DEFAULT_FIELDS
    _opco_on = {loose_name(f) for f in OPCO_DEFAULT_FIELDS}
    _spec = [(l, c) for l, c in _spec if loose_name(l) in _opco_on]
    print("OPCO approved defaults filled in: " + (", ".join(l for l, _ in _spec) or "none"))
    for _label, _c in _spec:
        if _c is None:
            print(f"Note: no '{_label}' column in the Reference - not set for OPCO approved positions.")
    if any(l == "Joiner Month" for l, _ in _spec) and _jm_col is not None and _exit_col is None:
        print("Note: no 'Exit Date' column - Joiner Month not set for OPCO approved positions.")
    _counts = {l: 0 for l, _ in _spec}
    _no_exit = 0
    _lv_vacant = 0
    # Vacant position (Status = VACANT or no employee) -> never a leaver,
    # so LV-2027 is not set to YES
    _opco_status_col = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
    _opco_vacant = pd.Series(False, index=updated_ref_df.index)
    if _opco_status_col is not None:
        _opco_vacant |= clean_text_series(updated_ref_df[_opco_status_col]).eq(VACANT_STATUS_VALUE)
    if EMPLOYEE_NAME_COL in updated_ref_df.columns:
        _opco_vacant |= updated_ref_df[EMPLOYEE_NAME_COL].apply(is_vacant_or_blank)
    for _idx in updated_ref_df.index[_opco]:
        _pos = updated_ref_df.at[_idx, KEY_COL]
        _row = {
            KEY_COL: _pos,
            EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            "Exit Date": to_date(updated_ref_df.at[_idx, _exit_col]) if _exit_col is not None else pd.NaT,
        }
        _changed = False
        for _label, _c in _spec:
            if _c is None:
                continue
            _pre = updated_ref_df.at[_idx, _c]
            _row[f"{_label}_Pre"] = clean_compare_value(_pre)
            _row[f"{_label}_Post"] = clean_compare_value(_pre)
            if clean_compare_value(_pre) != "" and not (_label == "Joiner Month" and to_date(_pre) is pd.NaT
                                                       and str(clean_compare_value(_pre)) in ("0",)):
                continue  # has a value - retained
            if _label in ("Candidate Name", "IJP Req ID"):
                _val = OPCO_TBD_VALUE
            elif _label == "Joiner Month":
                _ed = _row["Exit Date"]
                if _ed is None or pd.isna(_ed):
                    _no_exit += 1
                    continue
                _val = _ed + pd.Timedelta(days=OPCO_JOINER_DAYS)
            elif _label == "LV-2027" and _opco_vacant[_idx]:
                _lv_vacant += 1
                continue  # vacant position - never a leaver
            else:
                _val = "YES"
            updated_ref_df.at[_idx, _c] = _val
            _row[f"{_label}_Post"] = clean_compare_value(_val)
            _counts[_label] += 1
            _changed = True
            if is_protected(_c):
                opco_protected_set.add((_pos, _c))
        _row["Vacant"] = "YES" if _opco_vacant[_idx] else ""
        _row["Updated this run"] = "YES" if _changed else ""
        opco_rows.append(_row)
    print(f"OPCO APPROVED positions (not filled this month): {int(_opco.sum())} - blank fields filled: "
          + ", ".join(f"{l} {n}" for l, n in _counts.items())
          + (f" (Joiner Month left blank - no Exit Date: {_no_exit})" if _no_exit else "")
          + (f"; LV-2027 not set for vacant positions: {_lv_vacant}" if _lv_vacant else ""))
opco_updates_df = pd.DataFrame(opco_rows)


# ============================================================
# 9E. UPDATE HIRING_FLG
#
# YES if:
#   HIRING AGAINST PHYSICAL_RD = YES
#   OR JOINERS = YES
# ============================================================

HIRING_FLG_COL = "HIRING_FLG"
HIRING_AGAINST_COL = "HIRING AGAINST PHYSICAL_RD"
JOINERS_COL = "JOINERS"
JOINER_FLAG_CANDIDATES = ["JOINER FLAG", "JOINER_FLG", "JOINERS FLAG", "JOINERS_FLG", "JOINERS", "JOINER"]

# ------------------------------------------------------------
# Vacant in the PM file AND flag = YES in the PM file AND filled
# in the current month (same check as "Onboarded") -> flag removed.
# HIRING AGAINST PHYSICAL_RD is cleared here, before HIRING_FLG is
# derived from it; HIRING_FLG itself is cleared in 9E.1.
# ------------------------------------------------------------
flags_removed = []
sfh_demise_keys = set()  # filled in 9E: DEMISE positions keep their flags
demise_check_rows = []   # "DEMISE check" sheet (every Hyderabad position)


def remove_flag_for_filled(col):
    pm_col = find_column(ref_df, col)
    cur_col = find_column(updated_ref_df, col)
    if pm_col is None or cur_col is None:
        print(f"{col} removal for filled positions skipped - column missing.")
        return

    pm_yes = set(ref_df.loc[clean_text_series(ref_df[pm_col]).eq("YES"), KEY_COL].dropna())
    mask = updated_ref_df[KEY_COL].isin((filled_keys & pm_yes) - sfh_demise_keys)

    names = (
        updated_ref_df.loc[mask, EMPLOYEE_NAME_COL]
        if EMPLOYEE_NAME_COL in updated_ref_df.columns
        else pd.Series("", index=updated_ref_df.index[mask])
    )
    for pos, name in zip(updated_ref_df.loc[mask, KEY_COL], names):
        flags_removed.append({
            KEY_COL: pos, EMPLOYEE_NAME_COL: name,
            "Field": cur_col, "Pre": "YES", "Post": "",
        })

    updated_ref_df.loc[mask, cur_col] = None
    print(f"{cur_col} removed (vacant last month, filled this month): {int(mask.sum())}")


remove_flag_for_filled(HIRING_AGAINST_COL)

# ------------------------------------------------------------
# STATUS = VACANT -> HIRING AGAINST PHYSICAL_RD blank
# Runs BEFORE HIRING_FLG is derived from it (9E), so a VACANT row never
# gets HIRING_FLG = YES from HIRING AGAINST PHYSICAL_RD.
# ------------------------------------------------------------
hap_vacant_rows = []
if HAP_BLANK_IF_VACANT:
    _hv_col = find_column_loose(updated_ref_df, [HIRING_AGAINST_COL, "HIRING_AGAINST_PHYSICAL_RD"])
    _hv_st = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
    if _hv_col is None or _hv_st is None:
        print(f"Note: '{HIRING_AGAINST_COL}' or status column not found - "
              "not blanked for VACANT positions.")
    else:
        _hv_mask = (clean_text_series(updated_ref_df[_hv_st]).eq(VACANT_STATUS_VALUE)
                    & ~is_blank_series(updated_ref_df[_hv_col]))
        for _idx in updated_ref_df.index[_hv_mask]:
            hap_vacant_rows.append({
                KEY_COL: clean_compare_value(updated_ref_df.at[_idx, KEY_COL]),
                EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                    if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
                _hv_st: clean_compare_value(updated_ref_df.at[_idx, _hv_st]),
                f"{HIRING_AGAINST_COL}_Pre": clean_compare_value(updated_ref_df.at[_idx, _hv_col]),
                f"{HIRING_AGAINST_COL}_Post": "",
            })
        updated_ref_df[_hv_col] = updated_ref_df[_hv_col].astype(object)
        updated_ref_df.loc[_hv_mask, _hv_col] = None
        print(f"'{_hv_col}' made blank where '{_hv_st}' = {VACANT_STATUS_VALUE}: "
              f"{int(_hv_mask.sum())} position(s)")
hap_vacant_df = pd.DataFrame(hap_vacant_rows)


if HIRING_FLG_COL in updated_ref_df.columns:
    blank = pd.Series("", index=updated_ref_df.index)

    hiring_against = (
        clean_text_series(updated_ref_df[HIRING_AGAINST_COL])
        if HIRING_AGAINST_COL in updated_ref_df.columns
        else blank
    )
    joiners = (
        clean_text_series(updated_ref_df[JOINERS_COL])
        if JOINERS_COL in updated_ref_df.columns
        else blank
    )

    # HIRING_FLG = X (HIRING_FLG_IGNORE_VALUES), now or in the PM file
    # -> position ignored by every hiring flag rule below
    _hflg_ignore = ([str(v).strip().upper() for v in HIRING_FLG_IGNORE_VALUES]
                    if HIRING_FLG_IGNORE_ENABLED else [])
    hiring_flg_ignored = clean_text_series(updated_ref_df[HIRING_FLG_COL]).isin(_hflg_ignore)
    _pm_hflg_col = find_column(ref_df, HIRING_FLG_COL)
    if _pm_hflg_col is not None:
        hiring_flg_ignored |= updated_ref_df[KEY_COL].isin(set(
            ref_df.loc[clean_text_series(ref_df[_pm_hflg_col]).isin(_hflg_ignore), KEY_COL].dropna()))
    hiring_flg_ignored_keys = set(updated_ref_df.loc[hiring_flg_ignored, KEY_COL].dropna())
    print(f"{HIRING_FLG_COL} = {' / '.join(HIRING_FLG_IGNORE_VALUES)} -> ignored by the hiring "
          f"flag rules: {len(hiring_flg_ignored_keys)} position(s)")

    if RESET_HIRING_FLG:
        updated_ref_df.loc[~hiring_flg_ignored, HIRING_FLG_COL] = ""

    updated_ref_df.loc[
        (hiring_against.eq("YES") | joiners.eq("YES")) & ~hiring_flg_ignored, HIRING_FLG_COL
    ] = "YES"

    # --------------------------------------------------------
    # Position in this month's HC AND Sub Function Head Status was
    # BLANK in the PM file AND is Completed in Appian now
    # -> HIRING_FLG = YES. Any other PM value (In Progress, Completed,
    # ...) means no change.
    # Appian is matched on its lookup key (Position ID, Existing
    # Position ID for replacements, or FRC Code - see 9A.1); if Appian
    # has no such column the Reference's own Sub Function Head Status
    # is used instead.
    # --------------------------------------------------------
    sfh_appian_col = find_column_loose(appian_lookup_df, [SUB_FUNCTION_HEAD_COL, "Sub Function Head"])
    _sfh_ok = [str(v).strip().upper() for v in SFH_APPROVED_VALUES]
    if sfh_appian_col is not None:
        sfh_done_keys = set(
            appian_lookup_df.loc[
                clean_text_series(appian_lookup_df[sfh_appian_col]).isin(_sfh_ok),
                APPIAN_LOOKUP_KEY_COL,
            ].dropna()
        )
        sfh_source = f"Appian '{sfh_appian_col}'"
    elif SUB_FUNCTION_HEAD_COL in updated_ref_df.columns:
        sfh_done_keys = set(
            updated_ref_df.loc[
                clean_text_series(updated_ref_df[SUB_FUNCTION_HEAD_COL]).isin(_sfh_ok), KEY_COL
            ].dropna()
        )
        sfh_source = f"Reference '{SUB_FUNCTION_HEAD_COL}' (Appian column not found)"
    else:
        sfh_done_keys = set()
        sfh_source = None

    # Only rows that were BLANK in the PM file qualify
    pm_sfh_col = find_column_loose(ref_df, [SUB_FUNCTION_HEAD_COL, "Sub Function Head"])
    if pm_sfh_col is not None:
        pm_sfh_blank_keys = set(ref_df.loc[is_blank_series(ref_df[pm_sfh_col]), KEY_COL].dropna())
    else:
        pm_sfh_blank_keys = set(ref_df[KEY_COL].dropna())
        print(f"Note: no '{SUB_FUNCTION_HEAD_COL}' in the PM file - treated as blank for all rows.")

    sfh_set_rows = []
    sfh_set_keys = set()       # every position the rule applied to (both outcomes)
    sfh_std_keys = set()       # hiring outcome (HIRING_FLG / LEAVER / JOINER = YES)
    sfh_demise_keys = set()    # DEMISE outcome (Work Location in DEMISE_LOCATIONS)
    sfh_phys_keys = set()      # hiring outcome with Status = PHYSICAL (HIRING AGAINST = YES)
    sfh_leaver_yes_keys = set()  # LEAVER set to YES (occupied positions only)
    sfh_leaver_col = find_column_prefix(updated_ref_df, LEAVER_CANDIDATES, "leaver")
    sfh_joiner_col = find_column_loose(updated_ref_df, JOINER_FLAG_CANDIDATES)
    sfh_hap_col = find_column_loose(updated_ref_df, [HIRING_AGAINST_COL, "HIRING_AGAINST_PHYSICAL_RD"])
    sfh_status_col = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
    sfh_loc_col = find_column_loose(updated_ref_df, WORK_LOCATION_CANDIDATES)
    pm_hiring_col_ref = find_column(ref_df, HIRING_FLG_COL)
    if sfh_source is None:
        print("Note: no Sub Function Head Status column in Appian or Reference - rule skipped.")
    else:
        # New positions this month were not in the PM file -> treated as
        # blank in PM (newly approved)
        sfh_new_keys = (sfh_done_keys & hc_keys & new_keys) if SFH_NEW_POSITIONS_EVEN_IF_PHYSICAL else set()
        sfh_mask = updated_ref_df[KEY_COL].isin(
            ((sfh_done_keys & hc_keys & pm_sfh_blank_keys) | sfh_new_keys) - hiring_flg_ignored_keys)
        if not SFH_RULE_ENABLED:
            sfh_mask = pd.Series(False, index=updated_ref_df.index)
            print("Sub Function Head rule is OFF (SFH_RULE_ENABLED = False) - no position "
                  "flagged by it (DEMISE still applies).")

        # Location like Hyderabad (DEMISE_LOCATIONS) -> DEMISE outcome.
        # Every location-like column is checked (Work Location, Location,
        # City, Site ...), in the current values and in the PM file.
        loc_cols = location_columns(updated_ref_df)
        in_demise_loc = pd.Series(False, index=updated_ref_df.index)
        for _c in loc_cols:
            in_demise_loc |= updated_ref_df[_c].apply(is_demise_location)
        pm_demise_loc_keys = set()
        for _c in location_columns(ref_df):
            pm_demise_loc_keys |= set(ref_df.loc[ref_df[_c].apply(is_demise_location), KEY_COL].dropna())
        in_demise_loc |= updated_ref_df[KEY_COL].isin(pm_demise_loc_keys)
        if not loc_cols:
            print(f"Note: no location column found in the Reference - {DEMISE_VALUE} outcome "
                  f"({' / '.join(DEMISE_LOCATIONS)}) cannot be applied.")
        else:
            print(f"Location columns checked for {' / '.join(DEMISE_LOCATIONS)}: "
                  f"{', '.join(loc_cols)} - {int(in_demise_loc.sum())} position(s) match")

        # Already DEMISE in the PM file -> left alone
        already_demise_keys = set()
        if pm_hiring_col_ref is not None:
            already_demise_keys = set(
                ref_df.loc[clean_text_series(ref_df[pm_hiring_col_ref]).eq(DEMISE_VALUE), KEY_COL].dropna()
            )
        if DEMISE_ONLY_NEWLY_APPROVED:
            demise_trigger = sfh_mask
        else:
            demise_trigger = updated_ref_df[KEY_COL].isin((sfh_done_keys & hc_keys) - already_demise_keys)
        # DEMISE is ONLY for VACANT positions (Status = VACANT or no
        # employee); an occupied Hyderabad position gets the normal
        # hiring outcome instead
        demise_vacant_only = pd.Series(False, index=updated_ref_df.index)
        if sfh_status_col is not None:
            demise_vacant_only |= clean_text_series(updated_ref_df[sfh_status_col]).eq(VACANT_STATUS_VALUE)
        if EMPLOYEE_NAME_COL in updated_ref_df.columns:
            demise_vacant_only |= updated_ref_df[EMPLOYEE_NAME_COL].apply(is_vacant_or_blank)
        sfh_demise = demise_trigger & in_demise_loc & demise_vacant_only & ~hiring_flg_ignored
        sfh_std = sfh_mask & ~(in_demise_loc & demise_vacant_only)
        # SFH_RULE_VACANT_ONLY: occupied (PHYSICAL) positions left unchanged
        sfh_occupied_skipped = (sfh_mask & ~demise_vacant_only & ~updated_ref_df[KEY_COL].isin(sfh_new_keys)
                                if SFH_RULE_VACANT_ONLY else pd.Series(False, index=updated_ref_df.index))
        sfh_std = sfh_std & ~sfh_occupied_skipped
        if sfh_hap_col is not None and sfh_status_col is not None:
            sfh_phys = sfh_std & clean_text_series(updated_ref_df[sfh_status_col]).eq(FILLED_STATUS_VALUE)
        else:
            sfh_phys = pd.Series(False, index=updated_ref_df.index)
            print(f"Note: '{HIRING_AGAINST_COL}' or status column not found - not set for "
                  "Sub Function Head positions.")
        sfh_std_keys = set(updated_ref_df.loc[sfh_std, KEY_COL])
        sfh_demise_keys = set(updated_ref_df.loc[sfh_demise, KEY_COL])
        sfh_set_keys = sfh_std_keys | sfh_demise_keys
        sfh_phys_keys = set(updated_ref_df.loc[sfh_phys, KEY_COL])
        hiring_flg_now = clean_text_series(updated_ref_df[HIRING_FLG_COL])
        std_new = int((sfh_std & hiring_flg_now.ne("YES")).sum())
        demise_new = int((sfh_demise & hiring_flg_now.ne(DEMISE_VALUE)).sum())

        # Vacant position (Status = VACANT or no employee): LEAVER stays
        # blank (a vacant position is never a leaver) and, for DEMISE,
        # Comments_RD = DEMISE
        vacant_now = pd.Series(False, index=updated_ref_df.index)
        if sfh_status_col is not None:
            vacant_now |= clean_text_series(updated_ref_df[sfh_status_col]).eq(VACANT_STATUS_VALUE)
        if EMPLOYEE_NAME_COL in updated_ref_df.columns:
            vacant_now |= updated_ref_df[EMPLOYEE_NAME_COL].apply(is_vacant_or_blank)
        sfh_demise_vacant = sfh_demise & vacant_now
        sfh_vacant = (sfh_std | sfh_demise) & vacant_now
        sfh_leaver_yes_keys = set(updated_ref_df.loc[(sfh_std | sfh_demise) & ~vacant_now, KEY_COL])

        # (label, column, new value) per outcome; None = made blank
        std_spec = [
            (HIRING_FLG_COL, HIRING_FLG_COL, "YES"),
            ("LEAVER", sfh_leaver_col, "YES"),
            ("JOINER", sfh_joiner_col, "YES"),
        ]
        demise_spec = [
            (HIRING_FLG_COL, HIRING_FLG_COL, DEMISE_VALUE),
            ("LEAVER", sfh_leaver_col, "YES"),
            (COMMENTS_RD_COL, comments_col, DEMISE_COMMENT),
            (NEW_POSITION_FLAG_COL, new_flag_col, DEMISE_VALUE),
            (HIRING_AGAINST_COL, sfh_hap_col, None),
        ]
        report_cols = [
            (HIRING_FLG_COL, HIRING_FLG_COL), ("LEAVER", sfh_leaver_col), ("JOINER", sfh_joiner_col),
            (HIRING_AGAINST_COL, sfh_hap_col), (COMMENTS_RD_COL, comments_col),
            (NEW_POSITION_FLAG_COL, new_flag_col),
        ]
        for idx in updated_ref_df.index[sfh_std | sfh_demise]:
            is_demise = bool(sfh_demise[idx])
            is_vacant_pos = bool(sfh_vacant[idx])
            spec = list(demise_spec if is_demise else std_spec)
            if is_vacant_pos:
                # Vacant: LEAVER blank; DEMISE comment becomes DEMISE_VACANT_COMMENT
                spec = [(l, c, None if l == "LEAVER"
                         else DEMISE_VACANT_COMMENT if (is_demise and l == COMMENTS_RD_COL)
                         else v) for l, c, v in spec]
            if not is_demise and sfh_phys[idx]:
                spec.append((HIRING_AGAINST_COL, sfh_hap_col, "YES"))
            row = {
                KEY_COL: updated_ref_df.at[idx, KEY_COL],
                EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                    if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
                "Work Location": (clean_compare_value(updated_ref_df.at[idx, sfh_loc_col])
                                  if sfh_loc_col is not None else ""),
                "Outcome": ((DEMISE_VALUE if is_demise else f"{HIRING_FLG_COL} = YES")
                            + (" (vacant)" if is_vacant_pos else "")),
            }
            for label, col in report_cols:
                pre = clean_compare_value(updated_ref_df.at[idx, col]) if col is not None else ""
                row[f"{label}_Pre"] = pre
                row[f"{label}_Post"] = pre  # unchanged unless set below
            for label, col, value in spec:
                if col is None:
                    row[f"{label}_Post"] = "(column not found)"
                    continue
                row[f"{label}_Post"] = "" if value is None else value
                updated_ref_df.at[idx, col] = value
            sfh_set_rows.append(row)

        for label, col, _ in std_spec + demise_spec:
            if col is None:
                print(f"Note: no {label} column found - not updated for Sub Function Head positions.")
        print(f"{HIRING_FLG_COL} / LEAVER / JOINER = YES where Sub Function Head Status was blank "
              f"in PM, {' / '.join(SFH_APPROVED_VALUES)} now ({sfh_source}) and position in HC: {int(sfh_std.sum())} "
              f"position(s), {std_new} newly set "
              f"(Completed but not blank in PM, ignored: {len((sfh_done_keys & hc_keys) - pm_sfh_blank_keys)})")
        print(f"'{sfh_hap_col}' set to YES for those with '{sfh_status_col}' = "
              f"{FILLED_STATUS_VALUE}: {int(sfh_phys.sum())}")
        print(f"{DEMISE_VALUE} outcome (VACANT positions only, location like "
              f"{' / '.join(DEMISE_LOCATIONS)}, "
              f"Sub Function Head Completed{' and blank in PM' if DEMISE_ONLY_NEWLY_APPROVED else ''}, "
              f"in HC, not already {DEMISE_VALUE}): {int(sfh_demise.sum())} position(s), "
              f"{demise_new} newly set - {HIRING_FLG_COL} and {NEW_POSITION_FLAG_COL} = "
              f"{DEMISE_VALUE}, LEAVER blank, {COMMENTS_RD_COL} = '{DEMISE_VACANT_COMMENT}', "
              f"{HIRING_AGAINST_COL} blank. Occupied Hyderabad positions: normal hiring outcome "
              f"({int((in_demise_loc & ~demise_vacant_only & sfh_std).sum())} position(s))")
        if SFH_RULE_VACANT_ONLY:
            print(f"Sub Function Head rule - occupied (PHYSICAL) positions left unchanged "
                  f"(SFH_RULE_VACANT_ONLY = True): {int(sfh_occupied_skipped.sum())}")
        if SFH_NEW_POSITIONS_EVEN_IF_PHYSICAL:
            _new_phys = updated_ref_df[KEY_COL].isin(sfh_new_keys) & sfh_std & ~demise_vacant_only
            print(f"Sub Function Head rule - NEW positions this month flagged even if occupied "
                  f"(SFH_NEW_POSITIONS_EVEN_IF_PHYSICAL = True): {len(sfh_new_keys)} new position(s) "
                  f"Completed, {int(_new_phys.sum())} of them occupied (PHYSICAL)")
        print(f"LEAVER left blank for vacant Sub Function Head positions "
              f"(a vacant position is never a leaver): {int(sfh_vacant.sum())}")

        # "DEMISE check" sheet: every VACANT position whose location is
        # like Hyderabad, with the reason it was or was not demised
        if sfh_appian_col is not None:
            sfh_now = dict(zip(appian_lookup_df[APPIAN_LOOKUP_KEY_COL], appian_lookup_df[sfh_appian_col]))
        elif SUB_FUNCTION_HEAD_COL in updated_ref_df.columns:
            sfh_now = dict(zip(updated_ref_df[KEY_COL], updated_ref_df[SUB_FUNCTION_HEAD_COL]))
        else:
            sfh_now = {}
        pm_sfh = dict(zip(ref_df[KEY_COL], ref_df[pm_sfh_col])) if pm_sfh_col is not None else {}
        pm_hiring_pm = (dict(zip(ref_df[KEY_COL], ref_df[pm_hiring_col_ref]))
                        if pm_hiring_col_ref is not None else {})
        pm_loc = {}
        for _c in location_columns(ref_df):
            for _k, _v in zip(ref_df[KEY_COL], ref_df[_c]):
                if pd.notna(_k) and clean_compare_value(_v) != "":
                    pm_loc[_k] = (pm_loc[_k] + " | " if _k in pm_loc else "") + str(clean_compare_value(_v))
        for idx in updated_ref_df.index[in_demise_loc & demise_vacant_only]:
            k = updated_ref_df.at[idx, KEY_COL]
            if pd.isna(k):
                continue
            if k in hiring_flg_ignored_keys:
                outcome = f"Not applied - {HIRING_FLG_COL} = {' / '.join(HIRING_FLG_IGNORE_VALUES)} (ignored)"
            elif k in sfh_demise_keys:
                outcome = (f"{DEMISE_VALUE} applied - vacant, {COMMENTS_RD_COL} = {DEMISE_VACANT_COMMENT}, "
                           "LEAVER blank"
                           if sfh_demise_vacant[idx] else
                           f"{DEMISE_VALUE} applied - {COMMENTS_RD_COL} = {DEMISE_COMMENT}")
            elif k not in hc_keys:
                outcome = "Not applied - position not in this month's HC"
            elif k not in sfh_done_keys:
                outcome = f"Not applied - Sub Function Head Status not {' / '.join(SFH_APPROVED_VALUES)} ({sfh_source})"
            elif k in already_demise_keys:
                outcome = f"Not applied - already {DEMISE_VALUE} in PM file"
            elif DEMISE_ONLY_NEWLY_APPROVED and k not in pm_sfh_blank_keys:
                outcome = ("Not applied - Sub Function Head Status not blank in PM file "
                           "(DEMISE_ONLY_NEWLY_APPROVED = True)")
            else:
                outcome = "Not applied"
            demise_check_rows.append({
                KEY_COL: k,
                EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                    if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
                "Location": " | ".join(
                    str(clean_compare_value(updated_ref_df.at[idx, c])) for c in loc_cols
                    if clean_compare_value(updated_ref_df.at[idx, c]) != ""
                ),
                "Location (PM)": pm_loc.get(k, ""),
                "In HC": "YES" if k in hc_keys else "NO",
                "Sub Function Head Status (PM)": clean_compare_value(pm_sfh.get(k, "")),
                "Sub Function Head Status (now)": clean_compare_value(sfh_now.get(k, "")),
                f"{HIRING_FLG_COL} (PM)": clean_compare_value(pm_hiring_pm.get(k, "")),
                "Outcome": outcome,
            })
        for _o, _n in pd.Series([r["Outcome"] for r in demise_check_rows]).value_counts().items():
            print(f"  {DEMISE_VALUE} check - {_o}: {_n}")
else:
    sfh_set_rows = []
    sfh_set_keys = set()
    sfh_std_keys = set()
    sfh_demise_keys = set()
    sfh_phys_keys = set()
    sfh_leaver_yes_keys = set()
    sfh_leaver_col = sfh_joiner_col = sfh_hap_col = None
    print(f"{HIRING_FLG_COL} not found. Skipping HIRING_FLG update.")

# ------------------------------------------------------------
# HIRING AGAINST PHYSICAL_RD = YES -> LEAVER = YES and JOINER = YES
# (every position, after the rules above; HIRING_FLG = X ignored)
# EXCEPTION: the same FRC Code (trailing _OLD ignored) is on ANOTHER row
# that is VACANT -> JOINER = YES on that vacant row, and the current
# (physical) row gets LEAVER = YES only (its JOINER is not set - a YES
# set earlier in this run is put back to last month's value).
# ------------------------------------------------------------
hap_lj_rows = []
if HAP_SETS_LEAVER_JOINER:
    _hap_col = find_column_loose(updated_ref_df, [HIRING_AGAINST_COL, "HIRING_AGAINST_PHYSICAL_RD"])
    _lv_col = find_column_prefix(updated_ref_df, LEAVER_CANDIDATES, "leaver")
    _jn_col = find_column_loose(updated_ref_df, JOINER_FLAG_CANDIDATES)
    _frc_c = find_column_loose(updated_ref_df, [FRC_COL])
    _st_c = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
    if _hap_col is None:
        print(f"Note: no '{HIRING_AGAINST_COL}' column - LEAVER / JOINER not set from it.")
    else:
        _ign = (updated_ref_df[KEY_COL].isin(hiring_flg_ignored_keys)
                if "hiring_flg_ignored_keys" in globals() else pd.Series(False, index=updated_ref_df.index))
        _hap_yes = clean_text_series(updated_ref_df[_hap_col]).eq("YES") & ~_ign
        for _lbl, _c in (("LEAVER", _lv_col), ("JOINER", _jn_col)):
            if _c is None:
                print(f"Note: no {_lbl} column found - not set from '{_hap_col}'.")
        if _frc_c is None:
            print("Note: no FRC Code column - same-FRC vacant row exception not applied.")

        # Vacant rows by FRC Code (trailing _OLD ignored)
        _vac = pd.Series(False, index=updated_ref_df.index)
        if _st_c is not None:
            _vac |= clean_text_series(updated_ref_df[_st_c]).eq(VACANT_STATUS_VALUE)
        if EMPLOYEE_NAME_COL in updated_ref_df.columns:
            _vac |= updated_ref_df[EMPLOYEE_NAME_COL].apply(is_vacant_or_blank)
        _vac_by_frc = {}
        if _frc_c is not None:
            for _i in updated_ref_df.index[_vac & ~_ign]:
                _f = clean_compare_value(updated_ref_df.at[_i, _frc_c])
                if str(_f).strip():
                    _vac_by_frc.setdefault(frc_base(_f), []).append(_i)

        # last month's JOINER (to undo a JOINER = YES set earlier in this run)
        _pm_jn_c = find_column_loose(ref_df, JOINER_FLAG_CANDIDATES)
        _pm_jn = (dict(zip(ref_df[KEY_COL], ref_df[_pm_jn_c])) if _pm_jn_c is not None else {})

        def _hap_set(idx, col, value, case, frc, other):
            row = {KEY_COL: clean_compare_value(updated_ref_df.at[idx, KEY_COL]),
                   EMPLOYEE_NAME_COL: (updated_ref_df.at[idx, EMPLOYEE_NAME_COL]
                                       if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
                   "FRC Code": frc, "Case": case, "Linked position": other}
            changed = False
            for lbl, c in (("LEAVER", _lv_col), ("JOINER", _jn_col), ("LV-2027", _lv27),
                           ("JN-2027", _jn27), (HIRING_FLG_COL, _hf_col)):
                pre = clean_compare_value(updated_ref_df.at[idx, c]) if c is not None else ""
                row[f"{lbl}_Pre"] = pre
                row[f"{lbl}_Post"] = pre
                if c is not None and c in value:
                    new = value[c]
                    if str(pre).strip().upper() != str(new).strip().upper():
                        updated_ref_df.at[idx, c] = (None if new == "" else new)
                        row[f"{lbl}_Post"] = new
                        changed = True
                        if is_protected(c):  # e.g. LV-2027 - kept by 9I
                            opco_protected_set.add((updated_ref_df.at[idx, KEY_COL], c))
            if changed:
                hap_lj_rows.append(row)

        _hf_col = HIRING_FLG_COL if HIRING_FLG_COL in updated_ref_df.columns else None
        # LV-2027 / JN-2027 for positions NOT OPCO approved
        _lv27 = find_column_loose(updated_ref_df, LV_2027_CANDIDATES) if HAP_SETS_LV_JN_IF_NOT_OPCO else None
        _jn27 = find_column_loose(updated_ref_df, JN_2027_CANDIDATES) if HAP_SETS_LV_JN_IF_NOT_OPCO else None
        _sa_c = find_column_loose(updated_ref_df, [STATUS_APPROVAL_COL])
        _not_opco = (~clean_text_series(updated_ref_df[_sa_c]).eq("OPCO APPROVED") if _sa_c is not None
                     else pd.Series(True, index=updated_ref_df.index))
        if HAP_SETS_LV_JN_IF_NOT_OPCO and (_lv27 is None or _jn27 is None):
            print("Note: LV-2027 / JN-2027 column not found - not set for positions not OPCO approved.")
        _n_lvjn = 0
        _n_same, _n_split = 0, 0

        def _lvjn_blank(idx, c):
            # like the OPCO rule: LV-2027 / JN-2027 only filled when BLANK
            return c is not None and clean_compare_value(updated_ref_df.at[idx, c]) == ""
        for _idx in updated_ref_df.index[_hap_yes]:
            _f = clean_compare_value(updated_ref_df.at[_idx, _frc_c]) if _frc_c is not None else ""
            _others = [i for i in _vac_by_frc.get(frc_base(_f), []) if i != _idx] if str(_f).strip() else []
            _k = updated_ref_df.at[_idx, KEY_COL]
            if _others:
                _n_split += 1
                _vac_keys = ", ".join(str(clean_compare_value(updated_ref_df.at[i, KEY_COL])) for i in _others)
                _set = {}
                if _lv_col is not None:
                    _set[_lv_col] = "YES"
                if _jn_col is not None:
                    _cur_j = str(clean_compare_value(updated_ref_df.at[_idx, _jn_col])).strip().upper()
                    _pm_j = clean_compare_value(_pm_jn.get(_k, ""))
                    if _cur_j == "YES" and str(_pm_j).strip().upper() != "YES":
                        _set[_jn_col] = _pm_j  # JOINER goes on the vacant row instead
                _lvjn = bool(_not_opco[_idx]) and (_lv27 is not None or _jn27 is not None)
                _n_lvjn += int(_lvjn)
                if _lvjn and _lvjn_blank(_idx, _lv27):
                    _set[_lv27] = "YES"   # leaver - physical row
                _hap_set(_idx, _set, _set, "Physical - LEAVER (same FRC on a vacant row)", _f, _vac_keys)
                for _vi in _others:
                    # JOINER (and JN-2027 if not OPCO approved) = YES on the
                    # vacant row -> HIRING_FLG = YES too
                    _vset = {}
                    if _jn_col is not None:
                        _vset[_jn_col] = "YES"
                    if _lvjn and _lvjn_blank(_vi, _jn27):
                        _vset[_jn27] = "YES"
                    if _vset:
                        if _hf_col is not None:
                            _vset[_hf_col] = "YES"
                        _hap_set(_vi, _vset, _vset,
                                 "Vacant row - JOINER (same FRC as a physical row)", _f,
                                 str(clean_compare_value(_k)))
            else:
                _n_same += 1
                _set = {c: "YES" for c in (_lv_col, _jn_col) if c is not None}
                if _not_opco[_idx] and (_lv27 is not None or _jn27 is not None):
                    _n_lvjn += 1
                    _set.update({c: "YES" for c in (_lv27, _jn27) if _lvjn_blank(_idx, c)})
                _hap_set(_idx, _set, _set, "Same row - LEAVER and JOINER", _f, "")
        print(f"'{_hap_col}' = YES -> LEAVER / JOINER = YES: {int(_hap_yes.sum())} position(s) - "
              f"{_n_same} same row, {_n_split} with the same FRC on a vacant row (LEAVER on the "
              f"physical row, JOINER on the vacant row); {len(hap_lj_rows)} row(s) changed")
        if HAP_SETS_LV_JN_IF_NOT_OPCO:
            print(f"  ... of which NOT OPCO approved -> LV-2027 / JN-2027 also set: {_n_lvjn} position(s)")
hap_lj_df = pd.DataFrame(hap_lj_rows, columns=[
    KEY_COL, EMPLOYEE_NAME_COL, "FRC Code", "Case", "Linked position",
    "LEAVER_Pre", "LEAVER_Post", "JOINER_Pre", "JOINER_Post",
    "LV-2027_Pre", "LV-2027_Post", "JN-2027_Pre", "JN-2027_Post",
    f"{HIRING_FLG_COL}_Pre", f"{HIRING_FLG_COL}_Post"])

hiring_flag_sfh_df = pd.DataFrame(sfh_set_rows, columns=[
    KEY_COL, EMPLOYEE_NAME_COL, "Work Location", "Outcome",
    f"{HIRING_FLG_COL}_Pre", f"{HIRING_FLG_COL}_Post",
    "LEAVER_Pre", "LEAVER_Post", "JOINER_Pre", "JOINER_Post",
    f"{HIRING_AGAINST_COL}_Pre", f"{HIRING_AGAINST_COL}_Post",
    f"{COMMENTS_RD_COL}_Pre", f"{COMMENTS_RD_COL}_Post",
    f"{NEW_POSITION_FLAG_COL}_Pre", f"{NEW_POSITION_FLAG_COL}_Post",
])
demise_check_df = pd.DataFrame(demise_check_rows, columns=[
    KEY_COL, EMPLOYEE_NAME_COL, "Location", "Location (PM)", "In HC", "Sub Function Head Status (PM)",
    "Sub Function Head Status (now)", f"{HIRING_FLG_COL} (PM)", "Outcome",
])


# ============================================================
# 9E.1 FILLED POSITIONS -> HIRING_FLG REMOVED
#
# Same rule as HIRING AGAINST PHYSICAL_RD above. Runs after 9E so
# the flag is not set back to YES.
# ============================================================

remove_flag_for_filled(HIRING_FLG_COL)

hiring_flag_removed_df = pd.DataFrame(
    flags_removed, columns=[KEY_COL, EMPLOYEE_NAME_COL, "Field", "Pre", "Post"]
)


# ------------------------------------------------------------
# One row per position: Field / Pre / Post rows become
# <Field>_Pre / <Field>_Post columns, plus a "Change" column
# (Vacant -> Filled, Employee changed, Vacated).
# ------------------------------------------------------------
_change_reason = dict(_status_reason)  # New position / Status blank in PM
for _, r in vacant_pm_check_df.iterrows():
    if r["Filled this month"] == "YES":
        _change_reason[r[KEY_COL]] = (
            "Employee changed" if r["Change"] == "Employee changed" else "Vacant -> Filled"
        )
for k in vacated_keys:
    _change_reason[k] = "Vacated"


def one_row_per_position(df):
    base_cols = [KEY_COL, EMPLOYEE_NAME_COL, "Change"]
    if df.empty:
        return pd.DataFrame(columns=base_cols)
    fields = list(dict.fromkeys(df["Field"]))  # keep first-seen order
    rows = {}
    for _, r in df.iterrows():
        key = clean_compare_value(r[KEY_COL])
        row = rows.setdefault(key, {
            KEY_COL: r[KEY_COL],
            EMPLOYEE_NAME_COL: r[EMPLOYEE_NAME_COL],
            "Change": _change_reason.get(r[KEY_COL], ""),
        })
        row[f"{r['Field']}_Pre"] = r["Pre"]
        row[f"{r['Field']}_Post"] = r["Post"]
    cols = base_cols + [f"{f}_{side}" for f in fields for side in ("Pre", "Post")]
    return pd.DataFrame(list(rows.values())).reindex(columns=cols)


filled_cleared_df = one_row_per_position(filled_cleared_df)
hiring_flag_removed_df = one_row_per_position(hiring_flag_removed_df)


# ============================================================
# 9F. VACANT POSITION -> LEAVER CLEARED (no exceptions)
#
# A vacant position can never be a leaver. Vacant = Status = VACANT,
# or no employee (Employee Name Vacant / Unspecified / blank). Runs
# after every other rule, so LEAVER = YES never stays on a vacant
# position. Column names are matched ignoring case.
# ============================================================

status_col = find_column_loose(updated_ref_df, STATUS_CANDIDATES)
leaver_col = find_column_prefix(updated_ref_df, LEAVER_CANDIDATES, "leaver")

if leaver_col is None:
    print("Leaver clearing skipped - no Leaver column found.")
else:
    vacant_status = pd.Series(False, index=updated_ref_df.index)
    if status_col is not None:
        vacant_status |= clean_text_series(updated_ref_df[status_col]).eq(VACANT_STATUS_VALUE)
    if EMPLOYEE_NAME_COL in updated_ref_df.columns:
        vacant_status |= updated_ref_df[EMPLOYEE_NAME_COL].apply(is_vacant_or_blank)
    had_leaver = vacant_status & ~is_blank_series(updated_ref_df[leaver_col])
    updated_ref_df.loc[vacant_status, leaver_col] = None
    print(f"'{leaver_col}' cleared for vacant positions ('{status_col}' = VACANT or no employee): "
          f"{int(vacant_status.sum())} position(s), {int(had_leaver.sum())} had a value")


# ============================================================
# 9G. LWD FROM MR_LEAVERS_CM (Termination Date)
#
# The CURRENT MONTH Employee ID (after the HC update) is compared
# with Employee ID in the leavers file; on a match, LWD is set to the
# leaver's Termination Date (latest date if listed more than once).
#
# Employees who have already exited (position Vacant / Employee ID
# blank in the current month) are not matched, so no Termination
# Date is added for them.
#
# Only records with Employee Class = "Employee" are compared (taken
# from the leavers file; if it has no Employee Class column, the
# Reference Data's Employee Class is used instead).
# ============================================================

LWD_COL = "LWD"
TERMINATION_DATE_CANDIDATES = [
    "Termination Date", "Terminate Date", "Terminated Date", "Date of Termination",
]
EMPLOYEE_ID_CANDIDATES = ["Employee ID", "EmployeeID", "Emp ID", "Employee Number"]
EMPLOYEE_CLASS_COL = "Employee Class"
EMPLOYEE_CLASS_VALUE = "EMPLOYEE"

lwd_updates_df = pd.DataFrame(columns=[
    KEY_COL, "Employee ID", EMPLOYEE_NAME_COL, "Global Career Band", "Work Location",
    "Functional Manager", f"{LWD_COL}_Pre", f"{LWD_COL}_Post",
])
leavers_unmatched_df = pd.DataFrame()


def first_column(df, candidates):
    for name in candidates:
        col = find_column(df, name)
        if col is not None:
            return col
    return None


if not os.path.exists(leavers_file):
    print(f"LWD update skipped - leavers file not found: {leavers_file}")
else:
    leavers_df = clean_columns(pd.read_excel(leavers_file))

    term_col = first_column(leavers_df, TERMINATION_DATE_CANDIDATES)
    lv_emp_col = first_column(leavers_df, EMPLOYEE_ID_CANDIDATES)
    cur_emp_col = first_column(updated_ref_df, EMPLOYEE_ID_CANDIDATES)

    if term_col is None:
        print("LWD update skipped - no 'Termination Date' column in the leavers file.")
    elif lv_emp_col is None:
        print("LWD update skipped - no 'Employee ID' column in the leavers file.")
    elif cur_emp_col is None:
        print("LWD update skipped - no 'Employee ID' column in the Reference Data Hierarchy.")
    else:
        lwd_col = find_column(updated_ref_df, LWD_COL)
        if lwd_col is None:
            lwd_col = LWD_COL
            updated_ref_df[lwd_col] = None
            print(f"Note: '{LWD_COL}' not found in Reference - column added.")

        # Only Employee Class = Employee
        lv_class_col = find_column(leavers_df, EMPLOYEE_CLASS_COL)
        ref_class_col = find_column(updated_ref_df, EMPLOYEE_CLASS_COL)
        if lv_class_col is not None:
            is_employee = clean_text_series(leavers_df[lv_class_col]).eq(EMPLOYEE_CLASS_VALUE)
            print(f"Leavers with Employee Class = Employee: {int(is_employee.sum())} "
                  f"of {len(leavers_df)} (others ignored for LWD)")
            leavers_df = leavers_df[is_employee].copy()
        elif ref_class_col is None:
            print(f"Note: no '{EMPLOYEE_CLASS_COL}' column in the leavers file or the "
                  "Reference - all leavers compared.")

        # Leaver Employee ID -> latest Termination Date
        leavers_df["_EMP"] = clean_position_id_series(leavers_df[lv_emp_col])
        leavers_df["_TERM_DATE"] = pd.to_datetime(leavers_df[term_col], errors="coerce")
        leaver_dates = (
            leavers_df.dropna(subset=["_EMP", "_TERM_DATE"])
            .sort_values("_TERM_DATE")
            .drop_duplicates("_EMP", keep="last")
            .set_index("_EMP")["_TERM_DATE"]
        )

        # Current month Employee ID of each Reference row. Blank if Vacant,
        # and ignored for positions not in this month's HC (removed positions
        # still carry last month's Employee ID).
        ref_emp = clean_position_id_series(updated_ref_df[cur_emp_col])
        ref_emp[~updated_ref_df[KEY_COL].isin(hc_keys)] = np.nan
        if lv_class_col is None and ref_class_col is not None:
            ref_is_employee = clean_text_series(updated_ref_df[ref_class_col]).eq(EMPLOYEE_CLASS_VALUE)
            ref_emp[~ref_is_employee] = np.nan
            print(f"Reference rows with Employee Class = Employee: {int(ref_is_employee.sum())}")

        hit = ref_emp.isin(leaver_dates.index)
        new_lwd = ref_emp[hit].map(leaver_dates)
        old_lwd = updated_ref_df.loc[hit, lwd_col]
        # boolean array (not a list) so an empty result still keeps the columns
        changed = np.array([values_differ(o, n) for o, n in zip(old_lwd, new_lwd)], dtype=bool)

        # Functional Manager name column (e.g. "Functional Manager Job Level
        # Employee Name"); ID / position-number columns are skipped
        fm_col = find_functional_manager_col(updated_ref_df)
        hit_rows = updated_ref_df.loc[hit].loc[changed]
        gcb_col = find_column_loose(updated_ref_df, GCB_CANDIDATES)
        loc_col = find_column_loose(updated_ref_df, WORK_LOCATION_CANDIDATES)

        lwd_updates_df = pd.DataFrame({
            KEY_COL: hit_rows[KEY_COL].values,
            "Employee ID": ref_emp[hit][changed].values,
            EMPLOYEE_NAME_COL: (hit_rows[EMPLOYEE_NAME_COL].values
                                if EMPLOYEE_NAME_COL in hit_rows.columns else ""),
            "Global Career Band": hit_rows[gcb_col].values if gcb_col is not None else "",
            "Work Location": hit_rows[loc_col].values if loc_col is not None else "",
            "Functional Manager": hit_rows[fm_col].values if fm_col is not None else "",
            # blank, 0 or placeholder dates -> blank LWD_Pre
            f"{LWD_COL}_Pre": [to_date(v) for v in old_lwd[changed]],
            f"{LWD_COL}_Post": new_lwd[changed].values,
        })
        if fm_col is None:
            print("Note: no Functional Manager name column found for the LWD updates sheet.")
        updated_ref_df.loc[hit, lwd_col] = new_lwd

        not_matched = (
            ~leavers_df["_EMP"].isin(set(ref_emp.dropna()))
            | leavers_df["_TERM_DATE"].isna()
        )
        leavers_unmatched_df = leavers_df[not_matched].drop(columns=["_EMP", "_TERM_DATE"])

        print(f"Leavers in file                  : {len(leavers_df)}")
        print(f"Reference rows matched on Emp ID : {int(hit.sum())}")
        print(f"LWD values changed               : {len(lwd_updates_df)}")
        if len(leavers_unmatched_df):
            print(f"Note: {len(leavers_unmatched_df)} leaver row(s) not in the current month "
                  "(already exited) or without a Termination Date - see 'Leavers not matched' sheet.")


# ============================================================
# 9H. GCB CHECK
#
# Where the blank GCBs in the output come from: already blank in the
# PM file, new positions with no GCB in HC, or GCB blank in HC.
# ============================================================

gcb_col = find_column_loose(updated_ref_df, GCB_CANDIDATES)
if gcb_col is None:
    print("Note: no GCB column found in the Reference.")
else:
    gcb_blank = is_blank_series(updated_ref_df[gcb_col])
    pm_gcb_col = find_column_loose(ref_df, GCB_CANDIDATES)
    pm_gcb_blank_keys = (
        set(ref_df.loc[is_blank_series(ref_df[pm_gcb_col]), KEY_COL].dropna())
        if pm_gcb_col is not None else set()
    )
    hc_gcb_col = find_column_loose(hc_df, GCB_CANDIDATES)
    hc_gcb_blank_keys = (
        set(hc_df.loc[is_blank_series(hc_df[hc_gcb_col]), KEY_COL].dropna())
        if hc_gcb_col is not None else set(hc_df[KEY_COL].dropna())
    )
    _keys = updated_ref_df[KEY_COL]
    print(f"'{gcb_col}' blank in the output: {int(gcb_blank.sum())} position(s) "
          f"(already blank in PM file: {int((gcb_blank & _keys.isin(pm_gcb_blank_keys)).sum())}, "
          f"new positions: {int((gcb_blank & _keys.isin(new_keys)).sum())}, "
          f"blank in HC: {int((gcb_blank & _keys.isin(hc_gcb_blank_keys)).sum())})")
    if hc_gcb_col is None:
        print("Note: no GCB column in the HC file "
              f"({' / '.join(GCB_CANDIDATES)}) - new positions get a blank GCB.")

# ------------------------------------------------------------
# LV-2027 / JN-2027 ONLY WHERE HIRING_FLG = YES
# Runs after every HIRING_FLG rule (9E, 9E.1). A YES put into LV-2027
# or JN-2027 this run on a row whose HIRING_FLG is not YES goes back to
# last month's value (blank for a new position).
# ------------------------------------------------------------
lv27_reverted_rows = []
_lvjn_check = []
if LV_2027_ONLY_IF_HIRING_FLG:
    _lvjn_check.append(("LV-2027", LV_2027_CANDIDATES))
if JN_2027_ONLY_IF_HIRING_FLG:
    _lvjn_check.append(("JN-2027", JN_2027_CANDIDATES))
if _lvjn_check and HIRING_FLG_COL not in updated_ref_df.columns:
    print(f"Note: no {HIRING_FLG_COL} column - LV-2027 / JN-2027 check skipped.")
    _lvjn_check = []
_hf_yes = (clean_text_series(updated_ref_df[HIRING_FLG_COL]).eq("YES")
           if HIRING_FLG_COL in updated_ref_df.columns else pd.Series(True, index=updated_ref_df.index))
_ref_keyed = ref_df.dropna(subset=[KEY_COL]).drop_duplicates(KEY_COL).set_index(KEY_COL)
for _lbl, _cands in _lvjn_check:
    _c = find_column_loose(updated_ref_df, _cands)
    if _c is None:
        print(f"Note: no {_lbl} column - {_lbl} / {HIRING_FLG_COL} check skipped.")
        continue
    _pm_c = find_column_loose(ref_df, _cands)
    _pm_map = _ref_keyed[_pm_c].to_dict() if _pm_c is not None else {}
    updated_ref_df[_c] = updated_ref_df[_c].astype(object)
    _n = 0
    for _idx in updated_ref_df.index[~_hf_yes]:
        _k = updated_ref_df.at[_idx, KEY_COL]
        _cur = clean_compare_value(updated_ref_df.at[_idx, _c])
        _pm = clean_compare_value(_pm_map.get(_k, ""))
        if str(_cur).strip().upper() != "YES" or str(_pm).strip().upper() == "YES":
            continue  # no YES set this run
        updated_ref_df.at[_idx, _c] = (None if _pm == "" else _pm)
        opco_protected_set.discard((_k, _c))
        _n += 1
        lv27_reverted_rows.append({
            KEY_COL: clean_compare_value(_k),
            EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            HIRING_FLG_COL: clean_compare_value(updated_ref_df.at[_idx, HIRING_FLG_COL]),
            "STATUS_APPROVAL": (clean_compare_value(updated_ref_df.at[_idx, STATUS_APPROVAL_COL])
                                if STATUS_APPROVAL_COL in updated_ref_df.columns else ""),
            "Field": _lbl,
            "Would be": _cur,
            "Kept (last month)": _pm,
        })
        # keep the OPCO / HAP sheets in line with the final value
        for _df in (opco_updates_df, hap_lj_df):
            if not _df.empty and f"{_lbl}_Post" in _df.columns:
                _m = _df[KEY_COL].map(lambda k: clean_compare_value(k) == clean_compare_value(_k))
                _df.loc[_m, f"{_lbl}_Post"] = _pm
    print(f"{_lbl} only where {HIRING_FLG_COL} = YES: {_n} position(s) put back to last month's value")
lv27_reverted_df = pd.DataFrame(lv27_reverted_rows, columns=[
    KEY_COL, EMPLOYEE_NAME_COL, HIRING_FLG_COL, "STATUS_APPROVAL",
    "Field", "Would be", "Kept (last month)"])


# ------------------------------------------------------------
# Comments_RD DEFAULTS (RAISE IJP / AWAITING FRC APPROVAL) ONLY WHERE
# HIRING_FLG = YES - removed on every other row
# ------------------------------------------------------------
comments_default_removed_rows = []
if COMMENTS_DEFAULTS_ONLY_IF_HIRING_FLG and HIRING_FLG_COL in updated_ref_df.columns:
    # compared ignoring case and extra / non-breaking spaces
    def _cd_norm(v):
        return " ".join(str(v).replace("\xa0", " ").split()).upper()
    _cd_vals = {_cd_norm(v) for v in COMMENTS_DEFAULTS_HIRING_ONLY}
    _cd_mask = (updated_ref_df[comments_col].fillna("").map(_cd_norm).isin(_cd_vals)
                & ~clean_text_series(updated_ref_df[HIRING_FLG_COL]).eq("YES"))
    for _idx in updated_ref_df.index[_cd_mask]:
        comments_default_removed_rows.append({
            KEY_COL: clean_compare_value(updated_ref_df.at[_idx, KEY_COL]),
            EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            HIRING_FLG_COL: clean_compare_value(updated_ref_df.at[_idx, HIRING_FLG_COL]),
            "STATUS_APPROVAL": (clean_compare_value(updated_ref_df.at[_idx, STATUS_APPROVAL_COL])
                                if STATUS_APPROVAL_COL in updated_ref_df.columns else ""),
            f"{comments_col}_Pre": clean_compare_value(updated_ref_df.at[_idx, comments_col]),
            f"{comments_col}_Post": "",
        })
    updated_ref_df[comments_col] = updated_ref_df[comments_col].astype(object)
    updated_ref_df.loc[_cd_mask, comments_col] = None
    print(f"{comments_col} defaults ({', '.join(COMMENTS_DEFAULTS_HIRING_ONLY)}) removed where "
          f"{HIRING_FLG_COL} is not YES: {int(_cd_mask.sum())} position(s)")
comments_default_removed_df = pd.DataFrame(comments_default_removed_rows)


# ============================================================
# 9I. FIELDS NEVER UPDATED (DO_NOT_UPDATE_FIELDS, e.g. LV 2027)
#
# Safety net: each value is checked against the Reference Data file
# (reference_file) and set back to it if anything above changed it,
# for every position in the Reference Data; new positions get them
# blank (the script never fills them).
# ============================================================

if protected_cols:
    _ref = ref_df.dropna(subset=[KEY_COL]).drop_duplicates(KEY_COL).set_index(KEY_COL)
    _keyed = updated_ref_df[KEY_COL].notna()
    _restored = 0
    for _c in protected_cols:
        if _c not in updated_ref_df.columns:
            continue
        _before = updated_ref_df.loc[_keyed, _c]
        # Reference Data value for existing positions, blank for new positions
        _after = updated_ref_df.loc[_keyed, KEY_COL].map(_ref[_c])
        _diff = np.array([values_differ(b, a) for b, a in zip(_before, _after)], dtype=bool)
        # Values the OPCO approved rule (9D.4) filled in are kept
        _diff &= np.array([(k, _c) not in opco_protected_set
                           for k in updated_ref_df.loc[_keyed, KEY_COL]], dtype=bool)
        if _diff.any():
            updated_ref_df.loc[_before.index[_diff], _c] = _after[_diff].tolist()
        _restored += int(_diff.sum())
    print(f"Fields never updated ({', '.join(protected_cols)}): checked against the "
          f"Reference Data - {_restored} value(s) corrected")

# ============================================================
# 9I.1 OLD_EMP_RD CHECK
#
# Every position whose OLD_EMP_RD is still blank, with the reason
# -> "OLD_EMP_RD blank" sheet.
# ============================================================

old_emp_blank_df = pd.DataFrame(columns=[KEY_COL, EMPLOYEE_NAME_COL, "Reason"])
if old_emp_ref_col is not None and old_emp_ref_col in updated_ref_df.columns:
    _blank = is_blank_series(updated_ref_df[old_emp_ref_col])
    _pm_name = dict(zip(ref_df[KEY_COL], ref_df[EMPLOYEE_NAME_COL])) \
        if EMPLOYEE_NAME_COL in ref_df.columns else {}
    _rows = []
    for _idx in updated_ref_df.index[_blank]:
        _k = updated_ref_df.at[_idx, KEY_COL]
        if pd.isna(_k):
            _why = "Blank Position Number - row not updated"
        elif _k not in hc_keys:
            _why = "Position not in this month's HC - not updated"
        elif _k in new_keys:
            _why = "New position - OLD_EMP_RD default not set (check the run log)"
        elif is_vacant_or_blank(_pm_name.get(_k, "")):
            _why = "Vacant last month and this month - no previous employee and no Resource Name in Appian"
        else:
            _why = "Not set - please report this position"
        _rows.append({
            KEY_COL: _k,
            EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
            "Reason": _why,
        })
    old_emp_blank_df = pd.DataFrame(_rows, columns=[KEY_COL, EMPLOYEE_NAME_COL, "Reason"])
    print(f"'{old_emp_ref_col}' still blank: {len(old_emp_blank_df)} position(s) "
          "(reasons on the 'OLD_EMP_RD blank' sheet)")
    for _reason, _n in old_emp_blank_df["Reason"].value_counts().items():
        print(f"  {_n} - {_reason}")

# ============================================================
# 9I.2 WEEKLY HIRING TRACKER (runs LAST)
#
# tracker_file (optional). Each tracker row is matched to a position on
# Position Number only. Per position the LATEST row is used (latest date in the first
# TRACKER_DATE_COLUMNS column found, else the last row in the file), and
# it updates Candidate Name, Joiner Month (joining date), IJP Req ID and
# Hiring Status (TRACKER_FIELDS, section 1). The tracker takes
# PRECEDENCE: its value replaces any value set before, also on positions
# filled this month (unless TRACKER_SKIP_FILLED_POSITIONS = True).
# Blank or filled, the tracker value is used: a blank tracker cell
# clears the Reference value (TRACKER_BLANK_CLEARS_VALUE = True).
# Runs AFTER every other rule, so the tracker value is final (it wins
# over any value set by an earlier rule). Changes -> "Hiring tracker updates"; rows not matched ->
# "Hiring tracker not matched".
# ============================================================

tracker_updates_df = pd.DataFrame()
tracker_unmatched_df = pd.DataFrame()
tracker_control_rows = []  # one row per matched position x tracker field (control file)
tracker_control_info = {}  # run figures for the control file Summary sheet
tracker_control_fields = []  # tracker fields in use (one control tab each)
tracker_target_cols = []   # Reference columns the tracker updates (added to MR Hiring Update)


def _ref_target(field):
    # Reference column for a TRACKER_FIELDS key (spelling-tolerant)
    lists = {
        "candidatename": CANDIDATE_NAME_CANDIDATES,
        "joinermonth": JOINER_MONTH_CANDIDATES + JOINING_DATE_CANDIDATES,
        "ijpreqid": IJP_REQ_ID_CANDIDATES,
        "hiringstatus": HIRING_STATUS_CANDIDATES,
    }
    return find_column_loose(updated_ref_df, [field] + lists.get(loose_name(field), []))


if not tracker_file or not os.path.exists(tracker_file):
    print(f"Weekly hiring tracker not found - step skipped: {tracker_file}")
else:
    # Sheet + header row: TRACKER_SHEET, else the first sheet with a
    # Position column and a TRACKER_FIELDS column (header in the first 20 rows)
    def _trk_header_row(raw):
        _pos_keys = {loose_name(n) for n in TRACKER_POSITION_COLUMNS}
        _fld_keys = {loose_name(n) for ns in TRACKER_FIELDS.values() for n in ns}
        for _r in range(min(20, len(raw))):
            _ks = {loose_name(v) for v in raw.iloc[_r].tolist() if pd.notna(v)}
            if _ks & _pos_keys and _ks & _fld_keys:
                return _r
        return None

    _xl = pd.ExcelFile(tracker_file)
    _sheets = ([sh for sh in _xl.sheet_names if loose_name(sh) == loose_name(TRACKER_SHEET)]
               if str(TRACKER_SHEET).strip() else _xl.sheet_names)
    if str(TRACKER_SHEET).strip() and not _sheets:
        print(f"WARNING: sheet '{TRACKER_SHEET}' not in the tracker file - first sheet used.")
        _sheets = _xl.sheet_names[:1]
    _trk_sheet, _trk_hdr = _sheets[0], 0
    for _sh in _sheets:
        _h = _trk_header_row(pd.read_excel(_xl, sheet_name=_sh, header=None, nrows=20))
        if _h is not None:
            _trk_sheet, _trk_hdr = _sh, _h
            break
    tracker_df = clean_columns(pd.read_excel(_xl, sheet_name=_trk_sheet, header=_trk_hdr))
    tracker_df = tracker_df.dropna(how="all")
    print(f"Weekly hiring tracker: {len(tracker_df)} row(s) read from {tracker_file} "
          f"(sheet '{_trk_sheet}', header row {_trk_hdr + 1})")

    # Tracker column per field / Reference column per field
    _tmap = []   # (field, tracker column, Reference column)
    for _field, _names in TRACKER_FIELDS.items():
        _tc = find_column_loose(tracker_df, _names)
        _rc = _ref_target(_field)
        if _tc is None:
            print(f"Note: tracker has no column for '{_field}' ({' / '.join(_names)}) - not updated.")
            continue
        if _rc is None:
            _rc = _field
            updated_ref_df[_rc] = None
            print(f"Note: no '{_field}' column in the Reference - column added.")
        if is_protected(_rc):
            print(f"Note: '{_rc}' is in DO_NOT_UPDATE_FIELDS - not updated from the tracker.")
            continue
        updated_ref_df[_rc] = updated_ref_df[_rc].astype(object)
        _tmap.append((_field, _tc, _rc))
        tracker_target_cols.append(_rc)
        print(f"  Tracker '{_tc}' -> Reference '{_rc}'")
        tracker_control_fields.append(_field)

    # Match each tracker row to a position
    _t_pos_col = find_column_loose(tracker_df, TRACKER_POSITION_COLUMNS)
    _ref_keys_all = set(updated_ref_df[KEY_COL].dropna())
    if _t_pos_col is None:
        print(f"WARNING: the tracker has no Position Number column "
              f"({' / '.join(TRACKER_POSITION_COLUMNS)}) - rows cannot be matched.")
    else:
        print(f"Tracker rows matched on '{_t_pos_col}'")
    _t_pos = (clean_position_id_series(tracker_df[_t_pos_col]) if _t_pos_col is not None
              else pd.Series(np.nan, index=tracker_df.index, dtype=object))
    # Matched on Position Number ONLY
    _matched_pos, _matched_how = [], []
    for _i in tracker_df.index:
        if pd.notna(_t_pos[_i]) and _t_pos[_i] in _ref_keys_all:
            _p, _how = _t_pos[_i], "Position Number"
        elif pd.notna(_t_pos[_i]):
            _p, _how = None, f"Position Number {_t_pos[_i]} not in the Reference"
        else:
            _p, _how = None, "No Position Number in the tracker row"
        _matched_pos.append(_p)
        _matched_how.append(_how)
    tracker_df["_POS"] = _matched_pos
    tracker_df["_HOW"] = _matched_how

    # Latest row per position
    _t_date_col = find_column_loose(tracker_df, TRACKER_DATE_COLUMNS)
    tracker_df["_ORDER"] = range(len(tracker_df))
    if _t_date_col is not None:
        tracker_df["_DATE"] = [to_date(v) if to_date(v) is not None else pd.NaT
                               for v in tracker_df[_t_date_col]]
        tracker_df["_DATE"] = pd.to_datetime(tracker_df["_DATE"], errors="coerce")
        print(f"Latest tracker row per position: latest '{_t_date_col}' (then the later row in the file)")
    else:
        tracker_df["_DATE"] = pd.NaT
        print("Latest tracker row per position: the last row in the file (no date column found)")
    _matched = tracker_df[tracker_df["_POS"].notna()]
    _latest = (_matched.sort_values(["_DATE", "_ORDER"], na_position="first")
               .drop_duplicates("_POS", keep="last"))

    # Update the Reference from the latest row
    _pos_idx = {k: i for i, k in zip(updated_ref_df.index, updated_ref_df[KEY_COL]) if pd.notna(k)}
    _rows, _skipped_filled = [], 0
    for _, _tr in _latest.iterrows():
        _p = _tr["_POS"]
        if TRACKER_SKIP_FILLED_POSITIONS and _p in filled_keys:
            _skipped_filled += 1
            for _field, _tc, _rc in _tmap:
                tracker_control_rows.append({
                    KEY_COL: _p, "Field": _field, "Reference column": _rc,
                    "Tracker column": _tc, "Tracker date": _tr["_DATE"],
                    "Value before": clean_compare_value(updated_ref_df.at[_pos_idx[_p], _rc]),
                    "Tracker value": clean_compare_value(_tr[_tc]),
                    "Result": "Skipped - position filled this month"})
            continue
        _idx = _pos_idx[_p]
        _rec = {KEY_COL: _p,
                EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                    if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
                "Matched on": _tr["_HOW"],
                "Tracker date": _tr["_DATE"]}
        _changed = False
        for _field, _tc, _rc in _tmap:
            _new = _tr[_tc]
            if loose_name(_field) in {loose_name(f) for f in TRACKER_DATE_FIELDS}:
                _d = to_date(_new)
                _new = _d if (_d is not None and not pd.isna(_d)) else _new
            _old = updated_ref_df.at[_idx, _rc]
            _ctrl = {KEY_COL: _p, "Field": _field, "Reference column": _rc,
                     "Tracker column": _tc, "Tracker date": _tr["_DATE"],
                     "Value before": clean_compare_value(_old),
                     "Tracker value": clean_compare_value(_new)}
            if (loose_name(_field) in {loose_name(x) for x in TRACKER_HIRING_FLG_ONLY_FIELDS}
                    and not (HIRING_FLG_COL in updated_ref_df.columns
                             and str(clean_compare_value(updated_ref_df.at[_idx, HIRING_FLG_COL]))
                             .strip().upper() == "YES")):
                if clean_compare_value(_new) == "" and clean_compare_value(_old) == "":
                    _ctrl["Result"] = "Blank in both - nothing to update"
                else:
                    _ctrl["Result"] = f"Skipped - {HIRING_FLG_COL} not YES"
                tracker_control_rows.append(_ctrl)
                continue
            if clean_compare_value(_new) == "":
                if clean_compare_value(_old) == "":
                    # blank in both -> nothing to update (not an exception)
                    _ctrl["Result"] = "Blank in both - nothing to update"
                    tracker_control_rows.append(_ctrl)
                    continue
                if (not TRACKER_BLANK_CLEARS_VALUE
                        or loose_name(_field) in {loose_name(x) for x in TRACKER_KEEP_IF_BLANK_FIELDS}):
                    _ctrl["Result"] = "Blank in tracker - Reference value kept"
                    tracker_control_rows.append(_ctrl)
                    continue  # blank in the tracker - Reference value kept
                _new = None  # TRACKER_BLANK_CLEARS_VALUE: blank tracker clears it
                _ctrl["Result"] = "Cleared - blank in tracker"
            else:
                _ctrl["Result"] = "Updated" if values_differ(_old, _new) else "Already the same"
            tracker_control_rows.append(_ctrl)
            if values_differ(_old, _new):
                _rec[f"{_field}_Pre"] = clean_compare_value(_old)
                _rec[f"{_field}_Post"] = clean_compare_value(_new)
                updated_ref_df.at[_idx, _rc] = _new
                _changed = True
        if _changed:
            _rows.append(_rec)
    tracker_updates_df = pd.DataFrame(_rows)
    tracker_control_info = {
        "Tracker file": tracker_file,
        "Tracker rows read": len(tracker_df),
        "Tracker rows matched to a position": int(tracker_df["_POS"].notna().sum()),
        "Tracker rows not matched": int(tracker_df["_POS"].isna().sum()),
        "Positions matched (latest row used)": int(_latest["_POS"].nunique()),
        "Positions updated": len(_rows),
        "Positions skipped - filled this month": (_skipped_filled if TRACKER_SKIP_FILLED_POSITIONS
                                                  else "n/a - tracker applied to filled positions too"),
        "Latest row picked by": (f"latest '{_t_date_col}'" if _t_date_col is not None
                                 else "last row in the file"),
    }
    tracker_unmatched_df = tracker_df[tracker_df["_POS"].isna()].copy()
    tracker_unmatched_df.insert(0, "Why not matched", tracker_unmatched_df["_HOW"])
    tracker_unmatched_df = tracker_unmatched_df.drop(columns=["_POS", "_HOW", "_ORDER", "_DATE"])
    print(f"Weekly hiring tracker: {_latest['_POS'].nunique()} position(s) matched, "
          f"{len(tracker_updates_df)} updated, "
          + (f"{_skipped_filled} skipped (filled this month), " if TRACKER_SKIP_FILLED_POSITIONS
             else "filled positions included (tracker takes precedence), ")
          + f"{len(tracker_unmatched_df)} row(s) not matched (see 'Hiring tracker not matched')")

# ============================================================
# 9I.3 HIRING STATUS - NOT OPCO APPROVED (after the tracker)
#
# HIRING_FLG = YES AND STATUS_APPROVAL is not "OPCO APPROVED" (e.g.
# AWAITING COO-BE-LEAD APPROVAL, or blank) AND Hiring Status is blank
# after the weekly tracker -> Hiring Status = HIRING_STATUS_NOT_OPCO_VALUE
# ("AWAITING FRC APPROVAL"). A Hiring Status from the tracker is never
# replaced. HIRING_FLG = X positions are not touched (HIRING_FLG not YES).
# Listed on the "Hiring Status fallback" sheet.
# ============================================================

hiring_status_fallback_rows = []
hiring_status_fallback_keys = set()   # (position as text, column) - OK in the tracker control
if HIRING_STATUS_FALLBACK_ENABLED:
    _hs_col = find_column_loose(updated_ref_df, ["Hiring Status"] + HIRING_STATUS_CANDIDATES)
    _sa_c = find_column_loose(updated_ref_df, [STATUS_APPROVAL_COL])
    if _hs_col is None:
        print("Hiring Status fallback skipped - no Hiring Status column in the Reference.")
    elif HIRING_FLG_COL not in updated_ref_df.columns:
        print(f"Hiring Status fallback skipped - no {HIRING_FLG_COL} column.")
    else:
        _not_opco_hs = (~clean_text_series(updated_ref_df[_sa_c]).eq("OPCO APPROVED") if _sa_c is not None
                        else pd.Series(True, index=updated_ref_df.index))
        _hs_mask = (clean_text_series(updated_ref_df[HIRING_FLG_COL]).eq("YES") & _not_opco_hs
                    & is_blank_series(updated_ref_df[_hs_col]))
        updated_ref_df[_hs_col] = updated_ref_df[_hs_col].astype(object)
        for _idx in updated_ref_df.index[_hs_mask]:
            _k = updated_ref_df.at[_idx, KEY_COL]
            updated_ref_df.at[_idx, _hs_col] = HIRING_STATUS_NOT_OPCO_VALUE
            hiring_status_fallback_keys.add((str(clean_compare_value(_k)), _hs_col))
            hiring_status_fallback_rows.append({
                KEY_COL: clean_compare_value(_k),
                EMPLOYEE_NAME_COL: (updated_ref_df.at[_idx, EMPLOYEE_NAME_COL]
                                    if EMPLOYEE_NAME_COL in updated_ref_df.columns else ""),
                STATUS_APPROVAL_COL: (clean_compare_value(updated_ref_df.at[_idx, _sa_c])
                                      if _sa_c is not None else ""),
                f"{_hs_col}_Pre": "",
                f"{_hs_col}_Post": HIRING_STATUS_NOT_OPCO_VALUE,
            })
        print(f"Hiring Status = '{HIRING_STATUS_NOT_OPCO_VALUE}' (HIRING_FLG = YES, not OPCO approved, "
              f"Hiring Status blank after the tracker): {len(hiring_status_fallback_rows)} position(s)")
hiring_status_fallback_df = pd.DataFrame(hiring_status_fallback_rows)

# ============================================================
# 9J. APPIAN CHECK SHEETS
#
# Value right after the Appian update (9A.2) vs the final value: a
# difference means a later rule (STATUS_APPROVAL, Comments_RD, hiring
# flags, ...) changed the Appian value again. Also the "Appian FRC
# check" sheet: positions whose FRC Code is in Appian but which did
# not get that Appian row, with the reason.
# ============================================================

_final = (
    updated_ref_df.dropna(subset=[KEY_COL]).drop_duplicates(KEY_COL).set_index(KEY_COL)
)
appian_later = {}  # position -> ["<field> = <final value>", ...]
for _c in appian_after.columns:
    if _c not in _final.columns:
        continue
    for _pos, _after in appian_after[_c].items():
        if _pos in _final.index and values_differ(_after, _final.at[_pos, _c]):
            appian_later.setdefault(_pos, []).append(
                f"{_c} = {clean_compare_value(_final.at[_pos, _c])}"
            )
            appian_stats[_c]["later"] += 1
_later = {c: s["later"] for c, s in appian_stats.items() if s["later"]}
if _later:
    print("Appian values changed again by a later rule: "
          + ", ".join(f"{c} {n}" for c, n in _later.items())
          + " (see the 'Appian changes' sheet)")

# "Appian field check": one row per APPIAN_CONFIG field, plus the
# columns in both files that are not listed
for _r in appian_field_check:
    _st = (appian_stats.get(_r["Reference Data column"])
           if _r["Result"] == "Updated from Appian" else None)
    _note = next((t for n, t in APPIAN_LATER_RULES.items()
                  if _r["Reference Data column"]
                  and loose_name(n) == loose_name(_r["Reference Data column"])), "")
    if _r["Result"] == NEW_ONLY_RESULT and _r["Reference Data column"] in appian_new_stats:
        _ns = appian_new_stats[_r["Reference Data column"]]
        _r["Positions with an Appian value"] = _ns["with_value"]
        _r["Values changed"] = _ns["changed"]
    if _st is not None:
        _r["Positions with an Appian value"] = _st["with_value"]
        _r["Values changed"] = _st["changed"]
        _r["Blank in Appian - Reference value kept"] = _st["kept"]
        _r["Changed again by a later rule"] = _st["later"]
        if _st["later"] and not _note:
            _note = "Changed by a later rule - see the 'Appian changes' sheet"
    _r["Note"] = _note
appian_field_check_df = pd.DataFrame(appian_field_check, columns=[
    "APPIAN_CONFIG field", "Appian Field (if given)", "Reference Data column",
    "Appian column", "Result", "Positions with an Appian value", "Values changed",
    "Blank in Appian - Reference value kept", "Changed again by a later rule", "Note",
])

# "Appian changes": one row per position - <field>_Pre / <field>_Post
# for each value Appian changed, and the values a later rule changed
_rows = []
for _pos in sorted(set(appian_changes) | set(appian_later), key=str):
    _row = {
        KEY_COL: clean_compare_value(_pos),
        EMPLOYEE_NAME_COL: (
            clean_compare_value(_final.at[_pos, EMPLOYEE_NAME_COL])
            if _pos in _final.index and EMPLOYEE_NAME_COL in _final.columns else ""
        ),
        "Matched on": appian_how_by_key.get(_pos, ""),
    }
    _row.update(appian_changes.get(_pos, {}))
    _row["Changed again by a later rule"] = "; ".join(appian_later.get(_pos, []))
    _rows.append(_row)
_change_cols = [f"{c}_{s}" for c, _ in appian_update_pairs + appian_new_only_pairs
                for s in ("Pre", "Post")]
appian_changes_df = pd.DataFrame(_rows, columns=(
    [KEY_COL, EMPLOYEE_NAME_COL, "Matched on"]
    + [c for c in _change_cols if any(c in r for r in _rows)]
    + ["Changed again by a later rule"]
))

# "Appian FRC check": positions whose FRC Code is in the Appian extract
# but which were not updated from the Appian row with that FRC Code,
# and why (e.g. that row was matched to another position on its
# Existing Position ID, or the FRC Code is on two positions)
_used_frc_by_key = dict(zip(appian_lookup_df[APPIAN_LOOKUP_KEY_COL], appian_lookup_df[FRC_COL]))
appian_rows_by_frc = {}
for _i, _f in appian_df[FRC_COL].items():
    if _f:
        appian_rows_by_frc.setdefault(_f, []).append(_i)


def frc_row_reasons(pos, frc):
    # Why position <pos> was not updated from the Appian row(s) with FRC Code <frc>
    reasons = []
    if pos in _used_frc_by_key:
        reasons.append(f"Updated from another Appian row (FRC Code "
                       f"{_used_frc_by_key[pos] or 'blank'}, matched on "
                       f"{appian_how_by_key.get(pos, '')})")
    for i in appian_rows_by_frc.get(frc, []):
        k = appian_df.at[i, APPIAN_LOOKUP_KEY_COL]
        if appian_row_reason[i]:
            reasons.append(f"Appian row not used: {appian_row_reason[i]}")
        elif pd.notna(k) and k != pos:
            reasons.append(f"Appian row matched to position {clean_compare_value(k)} "
                           f"- matched on {appian_match_how[i]}")
    return reasons


def join_values(values):
    return " | ".join(str(clean_compare_value(v)) for v in values if clean_compare_value(v) != "")


_frc_rows = []
_frc_out_col = find_column_loose(_final, [FRC_COL])
if _frc_out_col is not None:
    for _pos, _f in zip(_final.index, clean_frc_series(_final[_frc_out_col])):
        if not _f or _f not in appian_rows_by_frc or _used_frc_by_key.get(_pos) == _f:
            continue
        _ap = appian_df.loc[appian_rows_by_frc[_f]]
        _frc_rows.append({
            KEY_COL: clean_compare_value(_pos),
            EMPLOYEE_NAME_COL: (clean_compare_value(_final.at[_pos, EMPLOYEE_NAME_COL])
                                if EMPLOYEE_NAME_COL in _final.columns else ""),
            FRC_COL: _f,
            "In this month's HC": "YES" if _pos in hc_keys else "NO",
            "Appian Position ID": join_values(_ap[APPIAN_KEY_COL]),
            "Appian Existing Position ID": join_values(_ap[APPIAN_EXISTING_POS_COL]),
            "Appian Role Type": join_values(_ap[ROLE_TYPE_COL]),
            "Why not updated from this Appian row": "; ".join(frc_row_reasons(_pos, _f)),
        })
appian_frc_check_df = pd.DataFrame(_frc_rows, columns=[
    KEY_COL, EMPLOYEE_NAME_COL, FRC_COL, "In this month's HC", "Appian Position ID",
    "Appian Existing Position ID", "Appian Role Type", "Why not updated from this Appian row",
])
print(f"Positions whose FRC Code is in Appian but which were not updated from that "
      f"Appian row: {len(appian_frc_check_df)} (see the 'Appian FRC check' sheet)")


# ============================================================
# 10. COLUMN SEQUENCING FROM CONFIG
# ============================================================

final_column_order = get_export_column_order(config_df)
updated_ref_df = apply_column_sequence(updated_ref_df, final_column_order)

positions_removed_df = positions_removed_df.reindex(
    columns=updated_ref_df.columns, fill_value=""
)
# "new positions added in CM" shows the new rows as they are in the
# Reference output (status flag, GCB, flags and comments included)
new_positions_df = updated_ref_df[updated_ref_df[KEY_COL].isin(new_keys)].copy()
# How each new position was matched to Appian (its Appian fields stay
# blank when no Appian row was found)
_np_frc_col = find_column_loose(new_positions_df, [FRC_COL])
_np_frc = (
    clean_frc_series(new_positions_df[_np_frc_col])
    if _np_frc_col is not None
    else pd.Series("", index=new_positions_df.index)
)


def appian_match_text(key, frc):
    if key in appian_how_by_key:
        return appian_how_by_key[key]
    if frc and frc in appian_rows_by_frc:
        return "NOT MATCHED - " + "; ".join(frc_row_reasons(key, frc))
    return "NOT FOUND in Appian (no row with this Position ID or FRC Code)"


# (a list, not .str - with no new positions the column would be numeric)
_np_match = [appian_match_text(k, f) for k, f in zip(new_positions_df[KEY_COL], _np_frc)]
new_positions_df["Appian match"] = pd.Series(_np_match, index=new_positions_df.index, dtype=object)
_nf = sum(m.startswith("NOT") for m in _np_match)
print(f"New positions with no Appian row: {_nf} of {len(new_positions_df)} "
      "(see 'Appian match' on the 'new positions added in CM' sheet)")

if not other_changes_df.empty:
    ordered_cols = [
        c for c in [KEY_COL, OLD_EMP_RD_COL] if c in other_changes_df.columns
    ]
    remaining_cols = [c for c in other_changes_df.columns if c not in ordered_cols]
    other_changes_df = other_changes_df[ordered_cols + remaining_cols]
else:
    other_changes_df = pd.DataFrame(columns=[KEY_COL, OLD_EMP_RD_COL])


# ============================================================
# 11. JOB SUMMARY EXCEPTIONS
# ============================================================

job_summary_exclusions = get_job_summary_exclusions(config_df)
expected_job_value = normalise_text(EXPECTED_JOB_SUMMARY)

if JOB_SUMMARY_COL in updated_ref_df.columns:
    job_summary_clean = updated_ref_df[JOB_SUMMARY_COL].apply(normalise_text)
    job_summary_exceptions_df = updated_ref_df[
        (job_summary_clean != expected_job_value)
        & (~job_summary_clean.isin(job_summary_exclusions))
    ].copy()
else:
    job_summary_exceptions_df = pd.DataFrame()


# ============================================================
# 12. DATA TYPE HANDLING
# ============================================================

updated_ref_df = apply_data_types(updated_ref_df)
positions_removed_df = apply_data_types(positions_removed_df)
new_positions_df = apply_data_types(new_positions_df)
other_changes_df = apply_data_types(other_changes_df)
job_summary_exceptions_df = apply_data_types(job_summary_exceptions_df)


# ============================================================
# 12A. FRC RECONCILIATION REPORT
#
# APPIAN FRC vs REFERENCE FRC
# Uses cleaned copies so the exported Reference FRC is unchanged.
# Uses every Appian row, including those without a Position ID.
# ============================================================

if FRC_COL in updated_ref_df.columns and FRC_COL in appian_df.columns:
    ref_frc = clean_frc_series(updated_ref_df[FRC_COL])
    appian_frc = clean_frc_series(appian_df[FRC_COL])

    # Historic FRCs (FRC_RECON_EXCLUDE_PATTERNS, e.g. REP/2025) left
    # out on both sides - compared ignoring case and spaces
    _frc_pats = [re.sub(r"\s+", "", str(p)).upper() for p in FRC_RECON_EXCLUDE_PATTERNS
                 if str(p).strip()]

    def _frc_historic(s):
        _s = s.str.replace(r"\s+", "", regex=True)
        return _s.apply(lambda v: bool(v) and any(p in v for p in _frc_pats))

    ref_hist = _frc_historic(ref_frc)
    appian_hist = _frc_historic(appian_frc)
    excluded_frc_df = pd.concat([
        updated_ref_df[ref_hist].astype(object).assign(**{"Source": "Reference"}),
        appian_df[appian_hist].astype(object).assign(**{"Source": "Appian"}),
    ], ignore_index=True)
    if not excluded_frc_df.empty:
        excluded_frc_df = excluded_frc_df[["Source"] + [c for c in excluded_frc_df.columns
                                                        if c != "Source"]]
    print(f"FRC reconciliation: historic FRCs left out ({', '.join(FRC_RECON_EXCLUDE_PATTERNS) or 'none'}): "
          f"{int(ref_hist.sum())} Reference row(s), {int(appian_hist.sum())} Appian row(s)")
    ref_frc = ref_frc.where(~ref_hist, "")
    appian_frc = appian_frc.where(~appian_hist, "")

    appian_frc_set = set(appian_frc) - {""}
    ref_frc_set = set(ref_frc) - {""}

    appian_not_in_ref = appian_df[
        appian_frc.isin(appian_frc_set - ref_frc_set)
    ].copy()

    ref_not_in_appian = updated_ref_df[
        ref_frc.isin(ref_frc_set - appian_frc_set)
    ].copy()

    control_summary_df = pd.DataFrame({
        "Metric": [
            "Total FRC in Appian",
            "Total FRC in Reference",
            "Matching FRC",
            "Appian FRC Not in Reference",
            "Reference FRC Not in Appian",
            "Historic FRC rows left out (Reference)",
            "Historic FRC rows left out (Appian)",
        ],
        "Count": [
            len(appian_frc_set),
            len(ref_frc_set),
            len(appian_frc_set & ref_frc_set),
            len(appian_frc_set - ref_frc_set),
            len(ref_frc_set - appian_frc_set),
            int(ref_hist.sum()),
            int(appian_hist.sum()),
        ],
    })

    with pd.ExcelWriter(frc_reconciliation_file, engine="openpyxl") as writer:
        control_summary_df.to_excel(writer, index=False, sheet_name="Control Summary")
        appian_not_in_ref.to_excel(writer, index=False, sheet_name="Appian_FRC_Not_in_Ref")
        ref_not_in_appian.to_excel(writer, index=False, sheet_name="Ref_FRC_Not_in_Appian")
        excluded_frc_df.to_excel(writer, index=False, sheet_name="Excluded_Historic_FRC")

    format_excel(frc_reconciliation_file)
else:
    print("FRC reconciliation skipped - FRC Code column missing.")


# ============================================================
# 12B. CREATE MR HIRING UPDATE FILE
# ============================================================

# Columns: MR_HIRING_UPDATE_COLUMNS (section 1), else the "Hiring Update"
# column on the Config sheet, else every column.
if MR_HIRING_UPDATE_COLUMNS:
    hiring_update_cols = list(MR_HIRING_UPDATE_COLUMNS)
    _hu_source = "MR_HIRING_UPDATE_COLUMNS (section 1)"
else:
    hiring_update_cols = get_hiring_update_columns(config_df)
    _hu_source = "'Hiring Update' on the Config sheet"

if HIRING_FLG_COL in updated_ref_df.columns:
    if hiring_update_cols:
        valid_hiring_cols, _hu_missing = [], []
        for _name in hiring_update_cols:
            _c = find_column_loose(updated_ref_df, [_name])
            if _c is None:
                _hu_missing.append(_name)
            elif _c not in valid_hiring_cols:
                valid_hiring_cols.append(_c)
        if _hu_missing:
            print(f"WARNING: MR Hiring Update - column(s) not found in the Reference, "
                  f"skipped: {', '.join(_hu_missing)}")
    else:
        valid_hiring_cols = list(updated_ref_df.columns)
        _hu_source = "every column (no list given)"

    # Fields updated from the weekly hiring tracker are always included
    _trk_skip = {loose_name(x) for x in TRACKER_FIELDS_NOT_IN_MR_WEEKLY}
    for _c in tracker_target_cols:
        if loose_name(_c) in _trk_skip:
            continue  # TRACKER_FIELDS_NOT_IN_MR_WEEKLY (e.g. Comments_RD)
        if _c in updated_ref_df.columns and _c not in valid_hiring_cols:
            valid_hiring_cols.append(_c)

    # Position Number first and HIRING_FLG always included
    if KEY_COL in valid_hiring_cols:
        valid_hiring_cols.remove(KEY_COL)
    valid_hiring_cols.insert(0, KEY_COL)
    if HIRING_FLG_COL not in valid_hiring_cols:
        valid_hiring_cols.append(HIRING_FLG_COL)
    print(f"MR Hiring Update columns ({len(valid_hiring_cols)}) from {_hu_source}")

    _hu_rows = clean_text_series(updated_ref_df[HIRING_FLG_COL]).eq("YES")
    _ref_key_txt = updated_ref_df[KEY_COL].apply(lambda k: str(clean_compare_value(k)))

    # Positions in HC whose HC FRC Code is not in Appian -> also included
    _frc_na_keys = set()
    if MR_WEEKLY_ADD_FRC_NOT_IN_APPIAN:
        if FRC_COL in appian_df.columns and pos_frc_hc:
            # not matched to an Appian row and its FRC Code (HC, else
            # Reference; trailing _OLD ignored) is on no Appian row
            _frc_na_keys = {str(clean_compare_value(k)) for k, v in appian_source.items()
                            if v.startswith("FRC Code not in Appian")}
        else:
            print("Note: FRC Code missing in HC or Appian - 'FRC not in Appian' rows not added.")
    _is_frc_na = _ref_key_txt.isin(_frc_na_keys)
    _extra = _is_frc_na & ~_hu_rows

    hiring_update_df = updated_ref_df[_hu_rows | _is_frc_na][valid_hiring_cols].copy()
    if MR_WEEKLY_ADD_FRC_NOT_IN_APPIAN:
        hiring_update_df[MR_WEEKLY_FRC_FLAG_COL] = np.where(
            _is_frc_na[hiring_update_df.index], "YES", "")
        print(f"MR Weekly: {int(_hu_rows.sum())} position(s) with {HIRING_FLG_COL} = YES + "
              f"{int(_extra.sum())} more whose HC FRC Code is not in Appian "
              f"({int(_is_frc_na.sum())} in total marked '{MR_WEEKLY_FRC_FLAG_COL}' = YES)")
    # Where each row's Appian details came from / why they are blank:
    # counts in the run log; a column only if MR_WEEKLY_APPIAN_SOURCE_COL is set
    _src_txt = {str(clean_compare_value(k)): v for k, v in appian_source.items()}
    _src_vals = [_src_txt.get(k, "Position not in this month's HC")
                 for k in _ref_key_txt[hiring_update_df.index]]
    for _s, _n in pd.Series(_src_vals, dtype=object).value_counts().items():
        print(f"  MR Weekly - Appian details: {_s}: {_n}")
    if MR_WEEKLY_APPIAN_SOURCE_COL:
        hiring_update_df[MR_WEEKLY_APPIAN_SOURCE_COL] = _src_vals

    hiring_update_df = apply_data_types(hiring_update_df)

    with pd.ExcelWriter(hiring_update_file, engine="openpyxl") as writer:
        hiring_update_df.to_excel(writer, index=False, sheet_name="MR_Hiring_Update")

    format_excel(hiring_update_file,
                 table_name=MR_WEEKLY_TABLE_NAME if MR_WEEKLY_AS_TABLE else None)
else:
    print("MR Hiring Update file skipped.")


# ============================================================
# 13. EXPORT OUTPUT FILES
#
# Config goes only to Reference output.
# New_Migrations is also retained.
# ============================================================

with pd.ExcelWriter(output_reference_file, engine="openpyxl") as writer:
    updated_ref_df.to_excel(writer, index=False, sheet_name="Reference_Data_CM")
    config_df.to_excel(writer, index=False, sheet_name="Config")
    appian_config_df.to_excel(writer, index=False, sheet_name="APPIAN_CONFIG")
    new_migrations_df.to_excel(writer, index=False, sheet_name="New_Migrations")

# ------------------------------------------------------------
# EXCEPTION REPORT
# ------------------------------------------------------------

with pd.ExcelWriter(exception_file, engine="openpyxl") as writer:
    positions_removed_df.to_excel(writer, index=False, sheet_name="positions removed")
    new_positions_df.to_excel(writer, index=False, sheet_name="new positions added in CM")
    other_changes_df.to_excel(writer, index=False, sheet_name="Other changes")
    appian_field_check_df.to_excel(writer, index=False, sheet_name="Appian field check")
    apply_data_types(appian_changes_df).to_excel(writer, index=False, sheet_name="Appian changes")
    apply_data_types(appian_not_matched_df).to_excel(writer, index=False, sheet_name="Appian not matched")
    apply_data_types(appian_frc_check_df).to_excel(writer, index=False, sheet_name="Appian FRC check")
    apply_data_types(appian_frc_fill_df).to_excel(writer, index=False, sheet_name="Appian FRC fill")
    job_summary_exceptions_df.to_excel(writer, index=False, sheet_name="Job Summary Exceptions")
    apply_data_types(lwd_updates_df).to_excel(writer, index=False, sheet_name="LWD updates")
    apply_data_types(leavers_unmatched_df).to_excel(writer, index=False, sheet_name="Leavers not matched")
    apply_data_types(hiring_flag_removed_df).to_excel(writer, index=False, sheet_name="Hiring flags removed")
    apply_data_types(hiring_flag_sfh_df).to_excel(writer, index=False, sheet_name="Hiring flag set (SFH)")
    apply_data_types(hap_lj_df).to_excel(writer, index=False, sheet_name="Leaver-Joiner set (HAP)")
    apply_data_types(hap_vacant_df).to_excel(writer, index=False, sheet_name="HAP blank (vacant)")
    apply_data_types(comments_default_removed_df).to_excel(writer, index=False,
                                                          sheet_name="Comments_RD defaults removed")
    apply_data_types(lv27_reverted_df).to_excel(writer, index=False, sheet_name="LV-JN-2027 no HIRING_FLG")
    apply_data_types(hiring_status_fallback_df).to_excel(writer, index=False, sheet_name="Hiring Status fallback")
    apply_data_types(demise_check_df).to_excel(writer, index=False, sheet_name="DEMISE check")
    filled_cleared_df.to_excel(writer, index=False, sheet_name="Filled-Vacated changes")
    vacant_pm_check_df.to_excel(writer, index=False, sheet_name="Filled-Changed check")
    apply_data_types(committed_offers_df).to_excel(writer, index=False, sheet_name="Committed Offers")
    apply_data_types(blanks_kept_df).to_excel(writer, index=False, sheet_name="Blank values kept")
    apply_data_types(new_defaults_df).to_excel(writer, index=False, sheet_name="Position defaults")
    apply_data_types(opco_updates_df).to_excel(writer, index=False, sheet_name="OPCO approved updates")
    apply_data_types(old_emp_blank_df).to_excel(writer, index=False, sheet_name="OLD_EMP_RD blank")
    apply_data_types(tracker_updates_df).to_excel(writer, index=False, sheet_name="Hiring tracker updates")
    apply_data_types(tracker_unmatched_df).to_excel(writer, index=False, sheet_name="Hiring tracker not matched")


# ------------------------------------------------------------
# HIRING TRACKER CONTROL FILE (only when the weekly tracker was read)
#   Summary        - run figures + per field: updated / same / blank / skipped
#   Tracker updates - every value the tracker changed in the Reference
#                    file: Position, Field, Pre (before the tracker) and
#                    Post (in the Reference output), Updated / Cleared
#   <Field> exceptions - ONE TAB PER TRACKER FIELD (e.g. "Joiner Month
#                    exceptions"), ONLY the exceptions for that field:
#                    Check = MISMATCH, plus the Results in
#                    TRACKER_CONTROL_EXCEPTION_RESULTS
#                    (value before, tracker value, value in the final
#                    Reference output, Check)
#   Not matched    - tracker rows not matched, with the reason
# ------------------------------------------------------------

tracker_control_df = pd.DataFrame()
if tracker_control_info:
    tracker_control_df = pd.DataFrame(tracker_control_rows, columns=[
        KEY_COL, "Field", "Reference column", "Tracker column", "Tracker date",
        "Value before", "Tracker value", "Result"])
    # Position Number compared as text (its data type can change before export)
    _final_idx = {str(clean_compare_value(k)): i
                  for i, k in zip(updated_ref_df.index, updated_ref_df[KEY_COL]) if pd.notna(k)}
    _emp, _final, _check = [], [], []
    for _, _r in tracker_control_df.iterrows():
        _i = _final_idx.get(str(clean_compare_value(_r[KEY_COL])))
        _rc = _r["Reference column"]
        _fv = (updated_ref_df.at[_i, _rc]
               if _i is not None and _rc in updated_ref_df.columns else None)
        _emp.append(updated_ref_df.at[_i, EMPLOYEE_NAME_COL]
                    if _i is not None and EMPLOYEE_NAME_COL in updated_ref_df.columns else "")
        _final.append(clean_compare_value(_fv))
        if _r["Result"] in ("Updated", "Already the same", "Cleared - blank in tracker"):
            _ok = not values_differ(_fv, _r["Tracker value"]) or (
                is_date_header(_r["Field"]) and to_date(_fv) is not None
                and not pd.isna(to_date(_fv)) and to_date(_fv) == to_date(_r["Tracker value"]))
        else:  # tracker value not used -> Reference value must be unchanged
            _ok = not values_differ(_fv, _r["Value before"])
        if not _ok and (str(clean_compare_value(_r[KEY_COL])), _rc) in hiring_status_fallback_keys:
            _ok = True  # blank after the tracker -> set by 9I.3 (not OPCO approved)
        _check.append("OK" if _ok else "MISMATCH")
    tracker_control_df.insert(1, EMPLOYEE_NAME_COL, _emp)
    tracker_control_df["Value in Reference output"] = _final
    tracker_control_df["Check"] = _check
    # Date fields (e.g. Joiner Month): values written as real dates
    _date_rows = tracker_control_df["Field"].apply(is_date_header)
    for _c in ("Value before", "Tracker value", "Value in Reference output"):
        tracker_control_df[_c] = tracker_control_df[_c].astype(object)
        for _i in tracker_control_df.index[_date_rows]:
            _d = to_date(tracker_control_df.at[_i, _c])
            if _d is not None and not pd.isna(_d):
                tracker_control_df.at[_i, _c] = _d

    # Value before AND tracker value both blank -> nothing to update:
    # not an exception and NOT counted anywhere (unless Check = MISMATCH)
    _both_blank = (tracker_control_df["Value before"].apply(lambda v: clean_compare_value(v) == "")
                   & tracker_control_df["Tracker value"].apply(lambda v: clean_compare_value(v) == ""))
    tracker_control_df = tracker_control_df[
        ~_both_blank | tracker_control_df["Check"].eq("MISMATCH")].reset_index(drop=True)
    _check = tracker_control_df["Check"].tolist()

    _summary = [{"Item": k, "Value": v} for k, v in tracker_control_info.items()]
    _summary.append({"Item": "Field checks OK", "Value": _check.count("OK")})
    _summary.append({"Item": "Field checks MISMATCH", "Value": _check.count("MISMATCH")})
    _exc_results = {loose_name(r) for r in TRACKER_CONTROL_EXCEPTION_RESULTS}
    _is_exc = (tracker_control_df["Check"].eq("MISMATCH")
               | tracker_control_df["Result"].apply(lambda r: loose_name(r) in _exc_results))
    _exceptions_df = tracker_control_df[_is_exc].reset_index(drop=True)
    _summary.append({"Item": "Exceptions (all field tabs)", "Value": len(_exceptions_df)})
    _exc_tabs = []
    _summary_df = pd.DataFrame(_summary)
    _results = ["Updated", "Already the same", "Cleared - blank in tracker",
                "Blank in tracker - Reference value kept",
                "Skipped - position filled this month", f"Skipped - {HIRING_FLG_COL} not YES"]
    # Only the result columns that can happen with the current settings
    if not TRACKER_BLANK_CLEARS_VALUE:
        _results.remove("Cleared - blank in tracker")
    if not TRACKER_SKIP_FILLED_POSITIONS:
        _results.remove("Skipped - position filled this month")
    _by_field = (tracker_control_df.groupby(["Field", "Result"]).size()
                 .unstack(fill_value=0).reindex(index=tracker_control_fields, columns=_results,
                                                fill_value=0)
                 .rename_axis("Field").reset_index())
    _by_field["Total"] = _by_field[_results].sum(axis=1)

    with pd.ExcelWriter(tracker_control_file, engine="openpyxl") as writer:
        _summary_df.to_excel(writer, index=False, sheet_name="Summary")
        _by_field.to_excel(writer, index=False, sheet_name="Summary",
                           startrow=len(_summary_df) + 2)
        # Every value the tracker changed in the Reference file (Pre -> Post)
        _upd = tracker_control_df[tracker_control_df["Result"].isin(
            ["Updated", "Cleared - blank in tracker"])]
        _upd_df = pd.DataFrame({
            KEY_COL: _upd[KEY_COL],
            EMPLOYEE_NAME_COL: _upd[EMPLOYEE_NAME_COL],
            "Field": _upd["Field"],
            "Reference column": _upd["Reference column"],
            "Pre (before tracker)": _upd["Value before"],
            "Post (Reference output)": _upd["Value in Reference output"],
            "Change": _upd["Result"].map({"Updated": "Updated",
                                          "Cleared - blank in tracker": "Cleared"}),
            "Tracker date": _upd["Tracker date"],
            "Check": _upd["Check"],
        }).reset_index(drop=True)
        apply_data_types(_upd_df).to_excel(writer, index=False, sheet_name="Tracker updates")
        # One tab per tracker field - only that field's exceptions
        # (a field with no exceptions still gets its tab, headers only)
        _used_names = {"summary", "not matched", "tracker updates"}
        for _field in tracker_control_fields:
            _name = re.sub(r"[\[\]\:\*\?\/\\]", " ", f"{_field} exceptions").strip()[:31]
            while _name.lower() in _used_names:
                _name = _name[:28] + f"_{len(_used_names)}"
            _used_names.add(_name.lower())
            _fdf = _exceptions_df[_exceptions_df["Field"] == _field].reset_index(drop=True)
            apply_data_types(_fdf).to_excel(writer, index=False, sheet_name=_name)
            _exc_tabs.append(f"{_name}: {len(_fdf)}")
        apply_data_types(tracker_unmatched_df).to_excel(writer, index=False, sheet_name="Not matched")
    print(f"Hiring tracker control: {len(tracker_control_df)} field check(s) - "
          f"{_check.count('OK')} OK, {_check.count('MISMATCH')} MISMATCH; "
          f"{len(_upd_df)} value(s) changed ('Tracker updates' tab); "
          f"{len(_exceptions_df)} exception(s) - per field tab: " + "; ".join(_exc_tabs))


# ============================================================
# 14. FORMAT OUTPUT FILES
# ============================================================

format_excel(output_reference_file)
format_excel(exception_file)
format_excel(tracker_control_file)

# HIRING_FLG cells that changed this run (vs the PM file) -> light green
hiring_flag_changed_keys = set()
pm_hiring_col = find_column(ref_df, HIRING_FLG_COL)
if pm_hiring_col is not None and HIRING_FLG_COL in updated_ref_df.columns:
    pm_hiring = {
        str(clean_compare_value(k)): str(clean_compare_value(v)).upper()
        for k, v in zip(ref_df[KEY_COL], ref_df[pm_hiring_col]) if pd.notna(k)
    }
    for k, v in zip(updated_ref_df[KEY_COL], updated_ref_df[HIRING_FLG_COL]):
        if pd.isna(k):
            continue
        key = str(clean_compare_value(k))
        if str(clean_compare_value(v)).upper() != pm_hiring.get(key, ""):
            hiring_flag_changed_keys.add(key)

    n_ref = highlight_cells(output_reference_file, "Reference_Data_CM", HIRING_FLG_COL, hiring_flag_changed_keys)
    n_hu = highlight_cells(hiring_update_file, "MR_Hiring_Update", HIRING_FLG_COL, hiring_flag_changed_keys)
    print(f"{HIRING_FLG_COL} changed this run: {len(hiring_flag_changed_keys)} position(s) "
          f"highlighted light green (Reference: {n_ref}, MR Hiring Update: {n_hu})")

# LEAVER / JOINER / HIRING AGAINST PHYSICAL_RD / Comments_RD / NEW_POSITION_FLAG
# set by the Sub Function Head rule (both outcomes) -> light green too
for _col, _ks in ((sfh_leaver_col, sfh_leaver_yes_keys), (sfh_joiner_col, sfh_std_keys),
                  (sfh_hap_col, sfh_phys_keys | sfh_demise_keys),
                  (comments_col, sfh_demise_keys), (new_flag_col, sfh_demise_keys)):
    if _col is not None and _ks:
        _keys = {str(clean_compare_value(k)) for k in _ks}
        highlight_cells(output_reference_file, "Reference_Data_CM", _col, _keys)
        highlight_cells(hiring_update_file, "MR_Hiring_Update", _col, _keys)


# ------------------------------------------------------------
# MR_Weekly table rebuilt LAST (after every highlight above), so the
# file always opens without Excel repairing / breaking the table:
# old tables removed, one table "Positions" over the whole sheet.
# ------------------------------------------------------------
def rebuild_excel_table(file_path, table_name, style):
    from openpyxl.worksheet.table import Table, TableStyleInfo
    if not os.path.exists(file_path):
        return
    wb = load_workbook(file_path)
    ws = wb.active
    for _t in list(ws.tables):          # remove any old/auto table
        del ws.tables[_t]
    ws.auto_filter.ref = None           # no sheet filter next to a table
    if ws.max_row < 1 or ws.max_column < 1 or ws.cell(1, 1).value in (None, ""):
        wb.save(file_path)
        return
    # headers must be text, not blank and unique
    _seen = set()
    for _c in range(1, ws.max_column + 1):
        _h = str(ws.cell(1, _c).value).strip() if ws.cell(1, _c).value not in (None, "") else f"Column{_c}"
        _base, _n = _h, 2
        while _h.lower() in _seen:
            _h, _n = f"{_base} ({_n})", _n + 1
        _seen.add(_h.lower())
        ws.cell(1, _c).value = _h
    # a table needs at least one data row
    _ref = f"A1:{get_column_letter(ws.max_column)}{max(ws.max_row, 2)}"
    tbl = Table(displayName=table_name, ref=_ref)
    tbl.tableStyleInfo = TableStyleInfo(name=style, showRowStripes=True)
    ws.add_table(tbl)
    wb.save(file_path)
    print(f"MR Weekly table '{table_name}' rebuilt over {_ref}")


if MR_WEEKLY_AS_TABLE:
    rebuild_excel_table(hiring_update_file, MR_WEEKLY_TABLE_NAME, EXCEL_TABLE_STYLE)


# ============================================================
# 15. COMPLETION MESSAGE
# ============================================================

print("")
print("Completed successfully.")
print(f"Reference output created: {output_reference_file}")
print(f"Exception report created: {exception_file}")

if os.path.exists(hiring_update_file):
    print(f"MR Hiring Update file created: {hiring_update_file}")

if os.path.exists(frc_reconciliation_file):
    print(f"FRC Reconciliation report created: {frc_reconciliation_file}")

if os.path.exists(tracker_control_file):
    print(f"Hiring Tracker Control file created: {tracker_control_file}")

print(f"Run log saved: {run_log_file}")

# Stop writing to the log file
sys.stdout = original_stream(sys.stdout)
sys.stderr = original_stream(sys.stderr)
