if (WScript.Arguments.length !== 1) {
  WScript.Echo("Usage: cscript //nologo //E:JScript recalculate_xlsx.js <xlsx-path>");
  WScript.Quit(2);
}

var workbookPath = WScript.Arguments.Item(0);
var app = null;
var workbook = null;

try {
  app = new ActiveXObject("ket.Application");
  app.Visible = false;
  app.DisplayAlerts = false;
  workbook = app.Workbooks.Open(workbookPath, 0, false);
  app.Calculation = -4105;
  app.Calculate();
  workbook.Save();
  WScript.Echo("recalculated=" + workbookPath);
} finally {
  if (workbook !== null) {
    workbook.Close(false);
  }
  if (app !== null) {
    app.Quit();
  }
}
