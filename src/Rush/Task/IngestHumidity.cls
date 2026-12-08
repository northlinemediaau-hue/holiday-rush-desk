/// LAYER 2, compiled and run on a GitHub runner. The scheduled task: read the weather, store it, raise one issue per spell of high humidity.
/// All the logic is Python (bridge/humidity_job.py). Registered by Rush.Install, hourly.
Class Rush.Task.IngestHumidity Extends %SYS.Task.Definition
{

Parameter TaskName = "Rush humidity ingest";

Method OnTask() As %Status
{
  Set sc = $$$OK
  Try {
    Set mod = ##class(%SYS.Python).Import("bridge.entry")
    Set report = mod."run_ingest_json"()
    Set ^Rush("lastIngest") = report
  } Catch ex {
    Set sc = ex.AsStatus()
  }
  Quit sc
}

}
