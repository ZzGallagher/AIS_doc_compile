/*
 * Insert the single formatted table from reference_standards.docx into the
 * rich-text content control tagged "reference_standards".
 *
 * Run with the default project folders:
 *   input/   target document
 *   config/  reference_standards.docx
 *   output/  generated document
 *   scripts/ this file
 *
 *   cscript.exe //nologo //E:JScript insert_reference_standards.js
 *
 * Or specify:
 *   cscript.exe //nologo //E:JScript insert_reference_standards.js ^
 *     "target.docx" "reference_standards.docx" "output.docx"
 *
 * The target document is never overwritten. If the requested output already
 * exists, a timestamp is appended automatically.
 */

function pad2(value)
{
    return value < 10 ? "0" + value : String(value);
}

function makeTimestamp()
{
    var now = new Date();
    return String(now.getFullYear()) +
        pad2(now.getMonth() + 1) +
        pad2(now.getDate()) + "_" +
        pad2(now.getHours()) +
        pad2(now.getMinutes()) +
        pad2(now.getSeconds());
}

function errorText(error)
{
    if (error === null || typeof error === "undefined")
    {
        return "Unknown error";
    }

    if (error.description)
    {
        return String(error.description);
    }

    if (error.message)
    {
        return String(error.message);
    }

    return String(error);
}

function createUniqueOutputPath(fileSystem, requestedPath)
{
    if (!fileSystem.FileExists(requestedPath))
    {
        return requestedPath;
    }

    var folder = fileSystem.GetParentFolderName(requestedPath);
    var fileName = fileSystem.GetFileName(requestedPath);
    var dotIndex = fileName.lastIndexOf(".");
    var stem = dotIndex >= 0 ? fileName.substring(0, dotIndex) : fileName;
    var extension = dotIndex >= 0 ? fileName.substring(dotIndex) : "";

    return fileSystem.BuildPath(
        folder,
        stem + "_" + makeTimestamp() + extension
    );
}

function getPaths(fileSystem)
{
    var scriptFolder = fileSystem.GetParentFolderName(WScript.ScriptFullName);
    var projectFolder = fileSystem.GetParentFolderName(scriptFolder);
    var inputFolder = fileSystem.BuildPath(projectFolder, "input");
    var configFolder = fileSystem.BuildPath(projectFolder, "config");
    var outputFolder = fileSystem.BuildPath(projectFolder, "output");
    var arguments = WScript.Arguments.Unnamed;
    var targetName =
        "3.RSC1.AIS.KX_AIS\u8239\u8236\u81ea\u52a8\u8bc6\u522b\u7cfb\u7edf_" +
        "\u53ef\u884c\u6027\u5206\u6790\u62a5\u544a.docx";
    var outputName =
        "3.RSC1.AIS.KX_AIS\u8239\u8236\u81ea\u52a8\u8bc6\u522b\u7cfb\u7edf_" +
        "\u53ef\u884c\u6027\u5206\u6790\u62a5\u544a_" +
        "\u5f15\u7528\u6807\u51c6\u63d2\u5165\u6d4b\u8bd5.docx";

    var targetPath = arguments.length > 0 ?
        arguments.Item(0) :
        fileSystem.BuildPath(inputFolder, targetName);

    var referencePath = arguments.length > 1 ?
        arguments.Item(1) :
        fileSystem.BuildPath(configFolder, "reference_standards.docx");

    var outputPath = arguments.length > 2 ?
        arguments.Item(2) :
        fileSystem.BuildPath(outputFolder, outputName);

    return {
        targetPath: fileSystem.GetAbsolutePathName(targetPath),
        referencePath: fileSystem.GetAbsolutePathName(referencePath),
        outputPath: fileSystem.GetAbsolutePathName(outputPath)
    };
}

function verifyFiles(fileSystem, paths)
{
    if (!fileSystem.FileExists(paths.targetPath))
    {
        throw new Error(
            "\u76ee\u6807\u6587\u6863\u4e0d\u5b58\u5728\uff1a\n" +
            paths.targetPath
        );
    }

    if (!fileSystem.FileExists(paths.referencePath))
    {
        throw new Error(
            "\u5f15\u7528\u6807\u51c6\u6587\u6863\u4e0d\u5b58\u5728\uff1a\n" +
            paths.referencePath
        );
    }

    if (paths.targetPath.toLowerCase() === paths.outputPath.toLowerCase())
    {
        throw new Error(
            "\u8f93\u51fa\u8def\u5f84\u4e0d\u80fd\u4e0e\u76ee\u6807\u6587\u6863\u8def\u5f84\u76f8\u540c\u3002"
        );
    }

    var outputFolder = fileSystem.GetParentFolderName(paths.outputPath);
    if (!fileSystem.FolderExists(outputFolder))
    {
        throw new Error(
            "\u8f93\u51fa\u6587\u4ef6\u5939\u4e0d\u5b58\u5728\uff1a\n" +
            outputFolder
        );
    }
}

function insertReferenceTable(targetDocument, referenceDocument)
{
    var tag = "reference_standards";
    var controls = targetDocument.SelectContentControlsByTag(tag);

    if (controls.Count !== 1)
    {
        throw new Error(
            "\u76ee\u6807\u6587\u6863\u4e2d Tag=" + tag +
            " \u7684\u5185\u5bb9\u63a7\u4ef6\u5e94\u4e3a 1 \u4e2a\uff0c\u5b9e\u9645\u4e3a " +
            controls.Count + " \u4e2a\u3002"
        );
    }

    var control = controls.Item(1);

    // wdContentControlRichText = 0
    if (Number(control.Type) !== 0)
    {
        throw new Error(
            "Tag=" + tag +
            " \u4e0d\u662f\u5bcc\u6587\u672c\u5185\u5bb9\u63a7\u4ef6\uff0cType=" +
            control.Type + "\u3002"
        );
    }

    if (Boolean(control.LockContents))
    {
        throw new Error(
            "Tag=" + tag +
            " \u7684\u5185\u5bb9\u5df2\u9501\u5b9a\uff0c\u65e0\u6cd5\u63d2\u5165\u8868\u683c\u3002"
        );
    }

    if (referenceDocument.Tables.Count !== 1)
    {
        throw new Error(
            "\u5f15\u7528\u6807\u51c6\u6587\u6863\u5e94\u53ea\u5305\u542b 1 \u5f20\u8868\u683c\uff0c\u5b9e\u9645\u4e3a " +
            referenceDocument.Tables.Count + " \u5f20\u3002"
        );
    }

    var sourceTable = referenceDocument.Tables.Item(1);
    var sourceRows = sourceTable.Rows.Count;
    var sourceColumns = sourceTable.Columns.Count;
    var sourceText = String(sourceTable.Range.Text);

    /*
     * FormattedText transfers table structure and direct formatting without
     * rebuilding rows/cells. The block-level rich-text control remains in
     * place and becomes the table's container.
     */
    control.Range.FormattedText = sourceTable.Range.FormattedText;

    controls = targetDocument.SelectContentControlsByTag(tag);
    if (controls.Count !== 1)
    {
        throw new Error(
            "\u63d2\u5165\u540e\u5bcc\u6587\u672c\u5185\u5bb9\u63a7\u4ef6\u672a\u4fdd\u7559\u3002"
        );
    }

    control = controls.Item(1);
    if (control.Range.Tables.Count !== 1)
    {
        throw new Error(
            "\u63d2\u5165\u540e\u63a7\u4ef6\u5185\u7684\u8868\u683c\u6570\u91cf\u4e0d\u662f 1\u3002"
        );
    }

    var insertedTable = control.Range.Tables.Item(1);

    if (insertedTable.Rows.Count !== sourceRows ||
        insertedTable.Columns.Count !== sourceColumns)
    {
        throw new Error(
            "\u63d2\u5165\u540e\u8868\u683c\u5c3a\u5bf8\u4e0d\u4e00\u81f4\uff1a" +
            "\u6e90\u8868 " + sourceRows + "x" + sourceColumns +
            "\uff0c\u63d2\u5165\u8868 " +
            insertedTable.Rows.Count + "x" + insertedTable.Columns.Count +
            "\u3002"
        );
    }

    if (String(insertedTable.Range.Text) !== sourceText)
    {
        throw new Error(
            "\u63d2\u5165\u540e\u7684\u8868\u683c\u6587\u672c\u4e0e\u6e90\u8868\u4e0d\u4e00\u81f4\u3002"
        );
    }

    return {
        rows: sourceRows,
        columns: sourceColumns
    };
}

function run()
{
    var fileSystem = new ActiveXObject("Scripting.FileSystemObject");
    var paths = getPaths(fileSystem);
    var outputPath;
    var wps = null;
    var targetDocument = null;
    var referenceDocument = null;
    var result = null;
    var saved = false;

    verifyFiles(fileSystem, paths);
    outputPath = createUniqueOutputPath(fileSystem, paths.outputPath);

    // Work only on a copy; the original target document remains unchanged.
    fileSystem.CopyFile(paths.targetPath, outputPath, false);

    try
    {
        wps = new ActiveXObject("kwps.Application");
        wps.Visible = WScript.Arguments.Named.Exists("visible");
        wps.DisplayAlerts = 0;

        targetDocument = wps.Documents.Open(outputPath);
        referenceDocument = wps.Documents.Open(
            paths.referencePath,
            false,
            true
        );

        result = insertReferenceTable(targetDocument, referenceDocument);

        targetDocument.Repaginate();
        targetDocument.Save();
        saved = true;
    }
    finally
    {
        if (referenceDocument !== null)
        {
            try
            {
                referenceDocument.Close(0);
            }
            catch (referenceCloseError)
            {
                // Preserve the original processing error, if any.
            }
            referenceDocument = null;
        }

        if (targetDocument !== null)
        {
            try
            {
                targetDocument.Close(0);
            }
            catch (targetCloseError)
            {
                // Preserve the original processing error, if any.
            }
            targetDocument = null;
        }

        if (wps !== null)
        {
            try
            {
                wps.Quit();
            }
            catch (quitError)
            {
                // Preserve the original processing error, if any.
            }
            wps = null;
        }

        if (typeof CollectGarbage === "function")
        {
            CollectGarbage();
        }
    }

    if (!saved)
    {
        throw new Error(
            "\u6587\u6863\u672a\u6210\u529f\u4fdd\u5b58\u3002"
        );
    }

    WScript.Echo(
        "\u5f15\u7528\u6807\u51c6\u8868\u63d2\u5165\u5b8c\u6210\u3002\n" +
        "\u8868\u683c\uff1a" + result.rows + " \u884c x " +
        result.columns + " \u5217\n" +
        "\u8f93\u51fa\u6587\u4ef6\uff1a" + outputPath
    );
}

try
{
    run();
}
catch (error)
{
    WScript.Echo(
        "\u5f15\u7528\u6807\u51c6\u8868\u63d2\u5165\u5931\u8d25\uff1a\n\n" +
        errorText(error)
    );
    WScript.Quit(1);
}
