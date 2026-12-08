/// LAYER 2, compiled and run on a GitHub runner. Everything done once at image build (and again, harmlessly, by Setup()).
/// Every property name below that is not obviously ours is a guess about Security.Applications (FIRST-RUN-UNKNOWNS.md U6, U7).
/// The values come from config/product_assumptions.json, read by Python, so changing a guess is a one-line edit there.
Class Rush.Install
{

/// Run in namespace SC. Order: passwords, web application, analytics switch, scheduled task.
ClassMethod Setup(configPath As %String = "/home/irisowner/app/config/product_assumptions.json") As %Status
{
  Set sc = $$$OK
  Set stream = ##class(%Stream.FileCharacter).%New()
  Set sc = stream.LinkToFile(configPath)
  Quit:$$$ISERR(sc) sc
  Set cfg = {}.%FromJSON(stream)
  Set ns = $NAMESPACE
  New $NAMESPACE
  Set $NAMESPACE = "%SYS"
  // The result of every step is kept, so a failure shows in /data/install.log.
  Set sc = ##class(Security.Users).UnExpireUserPasswords("*")
  Set sc1 = ..WebApp(cfg.webapp, ns)
  Set sc = $$$ADDSC(sc, sc1)
  If $$$ISOK(sc1), cfg.%IsDefined("analytics_app") { Set sc = $$$ADDSC(sc, ..Analytics(cfg."analytics_app")) }
  Set $NAMESPACE = ns
  Set sc2 = ..Task(cfg.task)
  Quit $$$ADDSC(sc, sc2)
}

ClassMethod WebApp(w As %DynamicObject, ns As %String) As %Status
{
  Set props("NameSpace") = ns
  Set props("DispatchClass") = w."dispatch_class"
  Set props("AutheEnabled") = w."authe_enabled"
  Set props("MatchRoles") = w."match_roles"
  Set props("Enabled") = w.enabled
  Set props("CookiePath") = w."cookie_path"
  Set props("UseCookies") = w."use_cookies"
  Set props("Description") = "Holiday Rush Desk"
  // Recurse: sub paths such as /rush/api/meta belong to this application too (the organiser's REST template does the same).
  Set props("Recurse") = w.recurse
  If '##class(Security.Applications).Exists(w.path) {
    Quit ##class(Security.Applications).Create(w.path, .props)
  }
  Quit ##class(Security.Applications).Modify(w.path, .props)
}

ClassMethod Analytics(a As %DynamicObject) As %Status
{
  Quit:'##class(Security.Applications).Exists(a.path) $$$OK
  Set props("DeepSeeEnabled") = a."deepsee_enabled"
  Quit ##class(Security.Applications).Modify(a.path, .props)
}

/// Create the hourly task unless one with this name exists.
ClassMethod Task(t As %DynamicObject) As %Status
{
  Set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM %SYS.Task WHERE Name = ?", t.name)
  If rs.%Next() { Quit $$$OK }
  Set task = ##class(%SYS.Task).%New()
  Set task.Name = t.name
  Set task.TaskClass = t."class"
  Set task.Description = "Reads Open-Meteo humidity and raises one issue per spell of high humidity."
  Set task.Settings = ""
  Set task.Priority = 0
  Set task.RunAsUser = "SuperUser"
  Set task.NameSpace = $NAMESPACE
  Set task.TimePeriod = 0
  Set task.TimePeriodEvery = 1
  Set task.DailyFrequency = 1
  Set task.DailyFrequencyTime = 0
  Set task.DailyIncrement = t."every_minutes"
  Set task.DailyStartTime = 0
  Set task.DailyEndTime = 86399
  Set task.StartDate = +$HOROLOG
  Quit task.%Save()
}

/// Print the task and when it will run next, for the discovery run (FIRST-RUN-UNKNOWNS.md U17).
/// DailyFrequencyTime is the unit of DailyIncrement. We set 0 and 60, meaning every 60 minutes if 0 is minutes.
/// If the output says the next run is days away, 0 means hours: set DailyFrequencyTime to 1 and DailyIncrement to 1.
ClassMethod ShowTask(name As %String = "Rush humidity ingest")
{
  Try {
    Set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT ID FROM %SYS.Task WHERE Name = ?", name)
    If 'rs.%Next() { Write "TASK NOT FOUND: ", name, ! Quit }
    Set task = ##class(%SYS.Task).%OpenId(rs.%Get("ID"))
    Write "TASK ", task.Name, " class ", task.TaskClass, " namespace ", task.NameSpace, !
    Write "TASK DailyFrequency ", task.DailyFrequency, " DailyFrequencyTime ", task.DailyFrequencyTime, " DailyIncrement ", task.DailyIncrement, !
    Write "TASK now ", $ZDATETIME($HOROLOG, 3), " next scheduled ", task.NextScheduled, " last started ", task.LastStarted, !
  } Catch ex {
    Write "SHOWTASK FAILED: ", ex.DisplayString(), !
  }
}

}
