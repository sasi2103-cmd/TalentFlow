[CmdletBinding()]
param(
    [switch]$Rollback,
    [string]$BackupFile
)

$ErrorActionPreference = "Stop"
$ProjectRoot = "D:\TalentFlow\backend"
$TargetFile = Join-Path $ProjectRoot "app\sow_parser.py"
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $TargetFile)) {
    throw "Cannot find active parser: $TargetFile"
}

if ($Rollback) {
    if ([string]::IsNullOrWhiteSpace($BackupFile)) {
        throw "Provide -BackupFile with the exact backup path printed during installation."
    }
    if (-not (Test-Path -LiteralPath $BackupFile)) {
        throw "Backup file not found: $BackupFile"
    }
    Copy-Item -LiteralPath $BackupFile -Destination $TargetFile -Force
    & $Python -m py_compile $TargetFile
    if ($LASTEXITCODE -ne 0) { throw "Restored file failed Python compilation." }
    Write-Host "Stage 1.4.1 rollback completed." -ForegroundColor Green
    exit 0
}

$source = Get-Content -LiteralPath $TargetFile -Raw -Encoding UTF8
$pattern = '(?s)def _extract_docx_file\(path: Path\) -> str:\r?\n.*?(?=\r?\ndef _convert_doc_with_word)'
if ([regex]::Matches($source, $pattern).Count -ne 1) {
    throw "Expected exactly one _extract_docx_file function before _convert_doc_with_word. No changes made."
}
if ($source.Contains("STAGE_1_4_1_DOCUMENT_ORDER_EXTRACTION")) {
    throw "Stage 1.4.1 marker already exists. No changes made."
}

$replacement = @'
def _extract_docx_file(path: Path) -> str:
    """Extract paragraphs and tables in their original Word document order.

    Handles nested tables by walking each table cell's XML children in order.
    Does not change text normalisation or downstream SOW parsing rules.
    """
    from docx import Document
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    doc = Document(str(path))
    parts: list[str] = []

    def iter_blocks(container):
        # A Document exposes its body; a table cell exposes its own CT_Tc.
        parent_element = container.element.body if hasattr(container, "element") else container._tc
        for child in parent_element.iterchildren():
            if isinstance(child, CT_P):
                yield Paragraph(child, container)
            elif isinstance(child, CT_Tbl):
                yield Table(child, container)

    def walk(container):
        for block in iter_blocks(container):
            if isinstance(block, Paragraph):
                value = block.text
                if value and value.strip():
                    parts.append(value)
            elif isinstance(block, Table):
                for row in block.rows:
                    for cell in row.cells:
                        walk(cell)

    # STAGE_1_4_1_DOCUMENT_ORDER_EXTRACTION
    walk(doc)
    return _normalise("\n".join(parts))


'@

$newSource = [regex]::Replace($source, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{
    param($match)
    return $replacement
}, 1)

if ($newSource -eq $source) { throw "Replacement made no changes." }

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = "D:\TalentFlow_Backups\Stage1_4_1_$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$backupPath = Join-Path $backupDir "sow_parser.py"
Copy-Item -LiteralPath $TargetFile -Destination $backupPath

try {
    Set-Content -LiteralPath $TargetFile -Value $newSource -Encoding UTF8
    & $Python -m py_compile $TargetFile
    if ($LASTEXITCODE -ne 0) { throw "Python compilation failed." }

    Push-Location $ProjectRoot
    try {
        & $Python -c "from app.sow_parser import _extract_docx_file; print('DOCX order extractor import: OK')"
        if ($LASTEXITCODE -ne 0) { throw "Import verification failed." }
    }
    finally {
        Pop-Location
    }

    Write-Host ""
    Write-Host "Stage 1.4.1 installed: DOCX paragraphs and tables are traversed in document order." -ForegroundColor Green
    Write-Host "Backup: $backupPath"
    Write-Host "Database: not accessed or modified."
}
catch {
    Copy-Item -LiteralPath $backupPath -Destination $TargetFile -Force
    Write-Host "Installation failed. Original parser automatically restored." -ForegroundColor Yellow
    Write-Host "Backup retained: $backupPath"
    throw
}
