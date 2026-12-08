/// LAYER 2, compiled and run on a GitHub runner. One row per hour of humidity (UTC). Key: HourUtc as (HOUR is an SQL reserved word, so the property is not called Hour) "YYYY-MM-DD HH:MM:SS".
Class Rush.Reading Extends %Persistent
{

Property HourUtc As %String(MAXLEN = 19) [ Required ];

Property Pct As %Double [ Required ];

Property TempC As %Double;

/// live, recorded or generated
Property Source As %String(MAXLEN = 20);

Index HourKey On HourUtc [ IdKey, PrimaryKey, Unique ];

}
