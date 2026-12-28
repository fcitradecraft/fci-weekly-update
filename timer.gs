// Google Apps Script: starts the GitHub workflows on time. Setup is in SETUP.md, step 8.
function weekly() { run("weekly.yml"); }
function monthly() { run("monthly.yml"); }

function run(workflow) {
  UrlFetchApp.fetch("https://api.github.com/repos/fcitradecraft/fci-weekly-update/actions/workflows/" + workflow + "/dispatches", {
    method: "post",
    contentType: "application/json",
    headers: { Authorization: "Bearer " + PropertiesService.getScriptProperties().getProperty("GITHUB_KEY") },
    payload: JSON.stringify({ ref: "main" }),
  });
}

// Run this once.
function setUp() {
  const pacific = "America/Los_Angeles";
  ScriptApp.newTrigger("weekly").timeBased().onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(5).inTimezone(pacific).create();
  ScriptApp.newTrigger("monthly").timeBased().onMonthDay(1).atHour(5).inTimezone(pacific).create();
}
