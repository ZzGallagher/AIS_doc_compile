/*
 * Export a Word-compatible document to PDF through the installed WPS Writer.
 *
 * Usage:
 *   cscript.exe //nologo //E:JScript wps_export_pdf.js input.docx output.pdf
 *
 * The input is opened read-only and never overwritten. The output path must
 * not already exist.
 */

function fail(message)
{
    WScript.StdErr.WriteLine("error: " + message);
    WScript.Quit(2);
}

if (WScript.Arguments.length !== 2)
{
    fail("expected input DOCX and output PDF paths");
}

var fileSystem = new ActiveXObject("Scripting.FileSystemObject");
var inputPath = fileSystem.GetAbsolutePathName(WScript.Arguments.Item(0));
var outputPath = fileSystem.GetAbsolutePathName(WScript.Arguments.Item(1));

if (!fileSystem.FileExists(inputPath))
{
    fail("input document does not exist: " + inputPath);
}
if (fileSystem.FileExists(outputPath))
{
    fail("output PDF already exists: " + outputPath);
}

var outputFolder = fileSystem.GetParentFolderName(outputPath);
if (!fileSystem.FolderExists(outputFolder))
{
    fileSystem.CreateFolder(outputFolder);
}

var wps = null;
var document = null;
try
{
    wps = new ActiveXObject("kwps.Application");
    wps.Visible = false;
    wps.DisplayAlerts = 0;
    document = wps.Documents.Open(inputPath, false, true);
    document.ExportAsFixedFormat(outputPath, 17);
    WScript.StdOut.WriteLine(outputPath);
}
catch (error)
{
    fail(error.description || error.message || String(error));
}
finally
{
    if (document !== null)
    {
        try
        {
            document.Close(false);
        }
        catch (ignoredDocumentClose)
        {
        }
    }
    if (wps !== null)
    {
        try
        {
            wps.Quit();
        }
        catch (ignoredWpsQuit)
        {
        }
    }
}
