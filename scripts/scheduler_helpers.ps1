function New-MoneyAgentHourlyTrigger {
    # RepetitionInterval is exposed by the -Once parameter set, not -Daily.
    # Omitting RepetitionDuration makes Task Scheduler repeat indefinitely.
    $startAt = (Get-Date).AddMinutes(1)
    New-ScheduledTaskTrigger -Once -At $startAt -RepetitionInterval (New-TimeSpan -Hours 1)
}

function Test-MoneyAgentHourlyTask {
    param(
        [Parameter(Mandatory = $true)]
        [string]$TaskName
    )

    $taskXmlText = Export-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    [xml]$taskXml = $taskXmlText
    $ns = New-Object System.Xml.XmlNamespaceManager($taskXml.NameTable)
    $ns.AddNamespace("task", "http://schemas.microsoft.com/windows/2004/02/mit/task")

    $interval = $taskXml.SelectSingleNode("//task:Triggers/task:TimeTrigger/task:Repetition/task:Interval", $ns)
    $duration = $taskXml.SelectSingleNode("//task:Triggers/task:TimeTrigger/task:Repetition/task:Duration", $ns)

    if ($null -eq $interval -or $interval.InnerText -ne "PT1H") {
        throw "Зарегистрированная задача не содержит почасового интервала PT1H."
    }
    if ($null -ne $duration -and -not [string]::IsNullOrWhiteSpace($duration.InnerText)) {
        throw "Повторение должно быть бессрочным, но найден Duration='$($duration.InnerText)'."
    }

    return $true
}
