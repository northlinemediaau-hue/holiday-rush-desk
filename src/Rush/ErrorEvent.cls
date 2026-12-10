/// LAYER 2, new: not yet compiled or run on a GitHub runner. Failures kept for the "Data health" panel (idea DPI-I-772).
/// RowKind "error" is one refused record or failed step. RowKind "run" is one line per load part or humidity run, so the page can say when it last ran.
/// Key: EKey, text made by bridge/errorlog.py. At most 5000 "error" rows are kept (the newest).
Class Rush.ErrorEvent Extends %Persistent
{

Property EKey As %String(MAXLEN = 80) [ Required ];

/// error or run
Property RowKind As %String(MAXLEN = 10);

/// load or humidity
Property Source As %String(MAXLEN = 20);

/// One load part (a table name) or the humidity job. A new run replaces the rows of its own scope.
Property RunScope As %String(MAXLEN = 80);

Property StepName As %String(MAXLEN = 80);

Property MessageText As %String(MAXLEN = 400);

Property RecordRef As %String(MAXLEN = 80);

Property AtUtc As %String(MAXLEN = 25);

/// For a "run" row: the counts of that run as JSON text.
Property DetailJson As %String(MAXLEN = 400);

Index EKeyKey On EKey [ IdKey, PrimaryKey, Unique ];

}
