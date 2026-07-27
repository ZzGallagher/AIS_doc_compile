/*
 * External WPS cover filler (Windows JScript / WSH).
 *
 * Why this is external:
 *   The tested WPS macro sandbox does not expose Application.FileSystem and
 *   blocks ADODB.Stream. Running this file with cscript.exe keeps the code in
 *   JavaScript, but lets it read UTF-8 JSON and automate WPS through COM.
 *
 * Default project layout:
 *   input/   cover copy.docx (Chinese file name, written below with escapes)
 *   config/  cover_data.json
 *   output/  cover copy_filled result.docx
 *   scripts/ this file
 *
 * Run with defaults:
 *   cscript.exe //nologo //E:JScript wps_fill_cover_from_json.js
 *
 * Or specify paths:
 *   cscript.exe //nologo //E:JScript wps_fill_cover_from_json.js ^
 *     "template.docx" "cover_data.json" "output.docx"
 *
 * Add /visible to show WPS while the script is running.
 * The template is never overwritten. If the output already exists, a
 * timestamp is appended automatically.
 */

function getFields()
{
    return [
        "doc_no",
        "software_no",
        "version",
        "stage",
        "security_level",
        "project_name",
        "doc_name",
        "company_name",
        "drafter_name",
        "draft_date",
        "checker_name",
        "check_date",
        "reviewer_name",
        "review_date",
        "cosigner_name",
        "cosign_date",
        "std_reviewer_name",
        "std_review_date",
        "approver_name",
        "approve_date"
    ];
}

function getMaxChars()
{
    return {
        doc_no: 12,
        software_no: 14,
        version: 10,
        stage: 3,
        security_level: 2,
        project_name: 18,
        doc_name: 10,
        company_name: 13,
        drafter_name: 6,
        draft_date: 10,
        checker_name: 6,
        check_date: 10,
        reviewer_name: 6,
        review_date: 10,
        cosigner_name: 6,
        cosign_date: 10,
        std_reviewer_name: 6,
        std_review_date: 10,
        approver_name: 6,
        approve_date: 10
    };
}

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

function readUtf8Text(filePath)
{
    var stream = null;

    try
    {
        stream = new ActiveXObject("ADODB.Stream");
        stream.Type = 2;
        stream.Charset = "utf-8";
        stream.Open();
        stream.LoadFromFile(filePath);

        var text = stream.ReadText(-1);
        stream.Close();
        stream = null;

        return String(text).replace(/^\uFEFF/, "");
    }
    catch (error)
    {
        if (stream !== null)
        {
            try
            {
                stream.Close();
            }
            catch (closeError)
            {
                // Keep the original file-read error.
            }
        }

        throw new Error(
            "\u65e0\u6cd5\u8bfb\u53d6 UTF-8 JSON \u6587\u4ef6\uff1a\n" +
            filePath + "\n" + errorText(error)
        );
    }
}

function parseJson(jsonText)
{
    try
    {
        if (typeof JSON !== "undefined" && typeof JSON.parse === "function")
        {
            return JSON.parse(jsonText);
        }

        // Compatibility fallback for older Windows Script Host engines.
        return eval("(" + jsonText + ")");
    }
    catch (error)
    {
        throw new Error("\u65e0\u6548\u7684 JSON\uff1a" + errorText(error));
    }
}

function hasOwn(objectValue, name)
{
    return Object.prototype.hasOwnProperty.call(objectValue, name);
}

function parseAndValidateData(jsonText)
{
    var data = parseJson(jsonText);
    var fields = getFields();
    var maxChars = getMaxChars();
    var errors = [];
    var index;
    var tag;
    var value;

    if (data === null || typeof data !== "object" ||
        Object.prototype.toString.call(data) === "[object Array]")
    {
        throw new Error("JSON \u6839\u8282\u70b9\u5fc5\u987b\u662f\u5bf9\u8c61\u3002");
    }

    for (index = 0; index < fields.length; index++)
    {
        tag = fields[index];

        if (!hasOwn(data, tag))
        {
            errors.push("\u7f3a\u5c11\u5b57\u6bb5\uff1a" + tag);
            continue;
        }

        value = data[tag];
        if (typeof value !== "string")
        {
            errors.push(tag + " \u5fc5\u987b\u662f\u5b57\u7b26\u4e32\u3002");
            continue;
        }

        if (/[\r\n\t]/.test(value))
        {
            errors.push(tag + " \u4e0d\u80fd\u5305\u542b\u56de\u8f66\u3001\u6362\u884c\u6216\u5236\u8868\u7b26\u3002");
        }

        if (value.length > maxChars[tag])
        {
            errors.push(
                tag + " \u957f\u5ea6\u4e3a " + value.length +
                "\uff0c\u8d85\u8fc7\u5c01\u9762\u5efa\u8bae\u4e0a\u9650 " +
                maxChars[tag] + "\u3002"
            );
        }
    }

    if (errors.length > 0)
    {
        throw new Error(
            "\u6570\u636e\u6821\u9a8c\u672a\u901a\u8fc7\uff1a\n\n" +
            errors.join("\n")
        );
    }

    return data;
}

function validateDocumentControls(document)
{
    var fields = getFields();
    var errors = [];
    var fieldIndex;
    var controlIndex;
    var tag;
    var controls;
    var control;

    for (fieldIndex = 0; fieldIndex < fields.length; fieldIndex++)
    {
        tag = fields[fieldIndex];
        controls = document.SelectContentControlsByTag(tag);

        if (controls.Count === 0)
        {
            errors.push("\u672a\u627e\u5230\u5185\u5bb9\u63a7\u4ef6 Tag\uff1a" + tag);
            continue;
        }

        for (controlIndex = 1; controlIndex <= controls.Count; controlIndex++)
        {
            control = controls.Item(controlIndex);

            if (Number(control.Type) !== 1)
            {
                errors.push(
                    tag + " \u7684\u7b2c " + controlIndex +
                    " \u4e2a\u63a7\u4ef6\u4e0d\u662f\u7eaf\u6587\u672c\u63a7\u4ef6\uff0cType=" +
                    control.Type
                );
            }

            if (Boolean(control.LockContents))
            {
                errors.push(
                    tag + " \u7684\u7b2c " + controlIndex +
                    " \u4e2a\u63a7\u4ef6\u5df2\u9501\u5b9a\u5185\u5bb9\u3002"
                );
            }
        }
    }

    if (errors.length > 0)
    {
        throw new Error(
            "\u6587\u6863\u63a7\u4ef6\u6821\u9a8c\u672a\u901a\u8fc7\uff1a\n\n" +
            errors.join("\n")
        );
    }
}

function fillDocumentControls(document, data)
{
    var fields = getFields();
    var zeroWidthSpace = "\u200B";
    var modifiedCount = 0;
    var fieldIndex;
    var controlIndex;
    var tag;
    var controls;
    var value;

    for (fieldIndex = 0; fieldIndex < fields.length; fieldIndex++)
    {
        tag = fields[fieldIndex];
        controls = document.SelectContentControlsByTag(tag);
        value = data[tag] === "" ? zeroWidthSpace : data[tag];

        for (controlIndex = 1; controlIndex <= controls.Count; controlIndex++)
        {
            controls.Item(controlIndex).Range.Text = value;
            modifiedCount++;
        }
    }

    return modifiedCount;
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
    var templateName = "\u5c01\u9762 - \u526f\u672c.docx";
    var outputName = "\u5c01\u9762 - \u526f\u672c_\u586b\u5145\u7ed3\u679c.docx";
    var arguments = WScript.Arguments.Unnamed;

    var templatePath = arguments.length > 0 ?
        arguments.Item(0) :
        fileSystem.BuildPath(inputFolder, templateName);

    var jsonPath = arguments.length > 1 ?
        arguments.Item(1) :
        fileSystem.BuildPath(configFolder, "cover_data.json");

    var outputPath = arguments.length > 2 ?
        arguments.Item(2) :
        fileSystem.BuildPath(outputFolder, outputName);

    return {
        templatePath: fileSystem.GetAbsolutePathName(templatePath),
        jsonPath: fileSystem.GetAbsolutePathName(jsonPath),
        outputPath: fileSystem.GetAbsolutePathName(outputPath)
    };
}

function run()
{
    var fileSystem = new ActiveXObject("Scripting.FileSystemObject");
    var paths = getPaths(fileSystem);
    var visible = WScript.Arguments.Named.Exists("visible");
    var outputPath;
    var jsonText;
    var data;
    var wps = null;
    var document = null;
    var saved = false;
    var modifiedCount = 0;

    if (!fileSystem.FileExists(paths.templatePath))
    {
        throw new Error(
            "\u6a21\u677f\u6587\u4ef6\u4e0d\u5b58\u5728\uff1a\n" +
            paths.templatePath
        );
    }

    if (!fileSystem.FileExists(paths.jsonPath))
    {
        throw new Error(
            "JSON \u6587\u4ef6\u4e0d\u5b58\u5728\uff1a\n" +
            paths.jsonPath
        );
    }

    if (paths.templatePath.toLowerCase() === paths.outputPath.toLowerCase())
    {
        throw new Error(
            "\u8f93\u51fa\u8def\u5f84\u4e0d\u80fd\u4e0e\u6a21\u677f\u8def\u5f84\u76f8\u540c\u3002"
        );
    }

    if (!fileSystem.FolderExists(fileSystem.GetParentFolderName(paths.outputPath)))
    {
        throw new Error(
            "\u8f93\u51fa\u6587\u4ef6\u5939\u4e0d\u5b58\u5728\uff1a\n" +
            fileSystem.GetParentFolderName(paths.outputPath)
        );
    }

    jsonText = readUtf8Text(paths.jsonPath);
    data = parseAndValidateData(jsonText);
    outputPath = createUniqueOutputPath(fileSystem, paths.outputPath);

    // Copy first so the original template is never edited.
    fileSystem.CopyFile(paths.templatePath, outputPath, false);

    try
    {
        wps = new ActiveXObject("kwps.Application");
        wps.Visible = visible;
        wps.DisplayAlerts = 0;

        document = wps.Documents.Open(outputPath);

        // Complete all checks before changing the first control.
        validateDocumentControls(document);
        modifiedCount = fillDocumentControls(document, data);

        document.Repaginate();
        document.Save();
        saved = true;
    }
    finally
    {
        if (document !== null)
        {
            try
            {
                document.Close(0);
            }
            catch (closeError)
            {
                // Preserve the original processing error, if any.
            }
            document = null;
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
            "\u6587\u6863\u672a\u6210\u529f\u4fdd\u5b58\u3002\u5df2\u4fdd\u7559\u8f93\u51fa\u526f\u672c\u4ee5\u4fbf\u6392\u67e5\uff1a\n" +
            outputPath
        );
    }

    WScript.Echo(
        "\u5c01\u9762\u586b\u5145\u5b8c\u6210\u3002\n" +
        "\u5df2\u4fee\u6539\u5185\u5bb9\u63a7\u4ef6\uff1a" + modifiedCount + "\n" +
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
        "\u5c01\u9762\u586b\u5145\u5931\u8d25\uff1a\n\n" +
        errorText(error)
    );
    WScript.Quit(1);
}
