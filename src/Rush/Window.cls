/// LAYER 2, compiled and run on a GitHub runner. One row per spell of high humidity that already has an issue.
Class Rush.Window Extends %Persistent
{

Property WKey As %String(MAXLEN = 40) [ Required ];

Property StartUtc As %String(MAXLEN = 25);

Property EndUtc As %String(MAXLEN = 25);

Property PeakPct As %Double;

Property IssueUid As %String(MAXLEN = 80);

Index WKeyKey On WKey [ IdKey, PrimaryKey, Unique ];

}
