"""Native Pack and Go bridge. Load only the running installation's local interop."""

import base64
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

import sw_cad as cad
from sw_com import active, invoke

SCRIPT = r"""
$ErrorActionPreference='Stop'
$env:PSModulePath=Join-Path $PSHOME 'Modules'
$sw=[Runtime.InteropServices.Marshal]::GetActiveObject("SldWorks.Application")
$dll=$env:SW_LOCAL_DLL
$sig=Get-AuthenticodeSignature -LiteralPath $dll
if($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'DASSAULT SYSTEMES SE'){throw 'Unexpected SOLIDWORKS signer'}
$assembly=[Reflection.AssemblyName]::GetAssemblyName($dll)
if($assembly.Name -ne 'SolidWorks.Interop.sldworks' -or [BitConverter]::ToString($assembly.GetPublicKeyToken()) -ne '7C-47-97-C3-E4-EE-AC-03'){throw 'Unexpected interop identity'}
[Reflection.Assembly]::LoadFrom($dll) | Out-Null
Add-Type -ReferencedAssemblies $dll -TypeDefinition @"
using System;
using System.IO;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;
public class NativePackage {
public static string[] Run(object obj,int pid,string source,string root,string dest){
var app=(ISldWorks)obj;
var doc=app.IActiveDoc2;
if(app.GetProcessID()!=pid || !String.Equals(doc.GetPathName(),source,StringComparison.OrdinalIgnoreCase) || doc.GetSaveFlag())
 throw new Exception("Active session or saved document changed");
var ext=doc.Extension;
var pg=ext.GetPackAndGo();
pg.IncludeDrawings=false;
pg.IncludeSimulationResults=false;
pg.IncludeToolboxComponents=true;
pg.IncludeSuppressed=true;
pg.FlattenToSingleFolder=true;
object raw;
if(!pg.GetDocumentNames(out raw)) throw new Exception("Cannot list package inputs");
var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
var sources=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
foreach(string input in (Array)raw){
 var file=Path.GetFullPath(input);
 if(!Path.IsPathRooted(input) || !file.StartsWith(root,StringComparison.OrdinalIgnoreCase) || !File.Exists(file) || !names.Add(Path.GetFileName(file)))
  throw new Exception("External, missing or duplicate package input");
 sources.Add(file);
 string suffix=Path.GetExtension(file).ToLowerInvariant();
 if(suffix!=".sldasm" && suffix!=".sldprt" && suffix!=".slddrw") throw new Exception("Non-native package input");
 for(string p=file;p!=null && p.Length>=root.Length;p=Path.GetDirectoryName(p)){
  if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new Exception("Linked package input");
 }
}
if(!sources.Contains(source)) throw new Exception("Source missing");
foreach(IModelDoc2 opened in (object[])app.GetDocuments()){
 if(sources.Contains(opened.GetPathName()) && opened.GetSaveFlag()) throw new Exception("Save referenced documents first");
}
if(names.Count==0 || !pg.SetSaveToName(true,dest)) throw new Exception("Cannot set package output");
var codes=(Array)ext.SavePackAndGo(pg);
foreach(object status in codes)if(Convert.ToInt32(status)!=0) throw new Exception("Package save failed "+status);
var result=new string[names.Count];
names.CopyTo(result);
return result;
}}
"@
$names=[NativePackage]::Run($sw,[int]$env:SW_LOCAL_PID,$env:SW_LOCAL_SOURCE,$env:SW_LOCAL_ROOT,$env:SW_LOCAL_DEST)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
ConvertTo-Json -InputObject @($names) -Compress
"""


def package(app, filepath):
    doc = active(app)
    source = cad.path_for(invoke(doc, "GetPathName"), cad.TYPES)
    target = cad.path_for(filepath, [".zip"], output=True)
    if invoke(doc, "GetSaveFlag"):
        raise ValueError("Save the document before packaging")
    dll = (
        Path(invoke(app, "GetExecutablePath")) / "api/redist/SolidWorks.Interop.sldworks.dll"
    ).resolve(strict=True)
    if not dll.is_relative_to(Path(os.environ["ProgramFiles"]).resolve(strict=True)):
        raise ValueError("Expected SOLIDWORKS interop under Program Files")
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        dest = Path(tmp) / "bundle.zip"
        env = dict(
            os.environ,
            SW_LOCAL_DLL=str(dll),
            SW_LOCAL_PID=str(invoke(app, "GetProcessID")),
            SW_LOCAL_ROOT=str(cad.workspace()) + os.sep,
            SW_LOCAL_SOURCE=str(source),
            SW_LOCAL_DEST=str(dest),
        )
        result = subprocess.run(
            [
                str(ps),
                "-NoProfile",
                "-NonInteractive",
                "-EncodedCommand",
                base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii"),
            ],
            env=env,
            capture_output=True,
            timeout=180,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(
                "Pack and Go failed. Check local interop, references and duplicate names. "
                + result.stderr.decode("utf8", "replace")[:450]
            )
        expected = {x.casefold() for x in json.loads(result.stdout.decode("utf-8-sig"))}
        with zipfile.ZipFile(dest) as z:
            names = z.namelist()
            if (
                len(names) != len(expected)
                or {Path(n).name.casefold() for n in names} != expected
                or any(not n or Path(n).name != n for n in names)
                or z.testzip()
            ):
                raise RuntimeError("Package manifest mismatch")
        dest.rename(target)
    return {"path": str(target), "files": names}
