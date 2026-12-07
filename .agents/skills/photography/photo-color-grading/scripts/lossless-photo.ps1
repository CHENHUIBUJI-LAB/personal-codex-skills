$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore
if (-not ('PhotoPixelCheck' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
public static class PhotoPixelCheck {
    public static bool Row(byte[] all, int offset, byte[] row) {
        return all.AsSpan(offset,row.Length).SequenceEqual(row);
    }
}
'@
}

function Get-GradeProfile($Frame) {
    if (!$Frame.ColorContexts -or !$Frame.ColorContexts.Count) { return }
    $stream = $Frame.ColorContexts[0].OpenProfileStream()
    if (!$stream) { throw 'Cannot read the primary color profile.' }
    try { (Get-FileHash -InputStream $stream -Algorithm SHA256).Hash }
    finally { $stream.Dispose() }
}

function Invoke-GradeExifTool {
    param([string[]]$Arguments)
    $tool = Get-Command exiftool -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $exe = if ($env:PHOTO_GRADING_EXIFTOOL) { $env:PHOTO_GRADING_EXIFTOOL }
        elseif ($tool) { $tool.Source }
    if (![IO.File]::Exists($exe)) {
        throw 'ExifTool is required on PATH or at PHOTO_GRADING_EXIFTOOL.'
    }
    $start = [Diagnostics.ProcessStartInfo]::new($exe)
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardInputEncoding = [Text.UTF8Encoding]::new($false)
    $start.StandardOutputEncoding = [Text.Encoding]::UTF8
    $start.Environment['LC_ALL'] = 'C'
    $start.Arguments = '-charset filename=UTF8 -charset UTF8 -@ -'
    $process = [Diagnostics.Process]::Start($start)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        $process.StandardInput.WriteLine(($Arguments -join "`n"))
        $process.StandardInput.Close()
        $process.WaitForExit()
        $errorText = $stderr.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0) { throw "ExifTool failed: $errorText" }
        $stdout.GetAwaiter().GetResult()
    } finally { $process.Dispose() }
}

function Get-GradeCaptureMetadata($Path) {
    $tags = @('-Orientation','-Make','-Model','-LensMake','-LensModel','-DateTimeOriginal','-CreateDate',
        '-OffsetTimeOriginal','-SubSecTimeOriginal','-FocalLength','-FocalLengthIn35mmFormat',
        '-FNumber','-ExposureTime','-ISO','-GPSLatitude','-GPSLatitudeRef','-GPSLongitude','-GPSLongitudeRef',
        '-GPSAltitude','-GPSAltitudeRef','-Artist','-Copyright')
    $data = (Invoke-GradeExifTool (@('-j','-G1','-n','-a') + $tags + @($Path)) | ConvertFrom-Json -AsHashtable -NoEnumerate)[0]
    return ,$data
}

function Copy-GradeExif {
    param([string]$Source, [string]$Target)
    # Keep standard EXIF fields, not previews or the geometry of another file.
    $before = Get-GradeCaptureMetadata $Source
    if ($before['IFD0:Orientation'] -and $before['IFD0:Orientation'] -ne 1) {
        throw "Unsupported EXIF orientation: $($before['IFD0:Orientation'])"
    }
    $keys = @($before.Keys | Where-Object { $_ -match '^(IFD0|ExifIFD|GPS):' })
    if (!$keys.Count) { return }
    Invoke-GradeExifTool @('-overwrite_original','-TagsFromFile',$Source,'-EXIF:all',
        '--IFD1:all','--MakerNotes:all','--ImageWidth','--ImageHeight','--ExifImageWidth','--ExifImageHeight',
        $Target) | Out-Null
    $after = Get-GradeCaptureMetadata $Target
    foreach ($key in $keys) {
        $same = $after.ContainsKey($key) -and $after[$key] -ceq $before[$key]
        if (!$same -and $after.ContainsKey($key) -and $key -in 'GPS:GPSLatitude','GPS:GPSLongitude','GPS:GPSAltitude') {
            # ExifTool can round a rewritten EXIF rational by a tiny amount.
            $same = [Math]::Abs([double]$after[$key] - [double]$before[$key]) -lt 1e-8
        }
        if (!$same) {
            throw "PNG did not preserve capture metadata $key"
        }
    }
}

function Read-GradePhoto {
    param([Parameter(Mandatory)][string]$Path)
    $full = (Get-Item -LiteralPath $Path).FullName
    $file = [IO.File]::OpenRead($full)
    try {
        $decoder = [Windows.Media.Imaging.BitmapDecoder]::Create($file,'PreservePixelFormat,IgnoreColorProfile','OnLoad')
        if ($decoder.Frames.Count -ne 1) { throw 'Expected a single-frame image.' }
        $frame = $decoder.Frames[0]
        if ($frame.Format.ToString() -notin 'Bgr24','Rgb24','Bgr32') {
            throw "This exporter requires opaque 8-bit RGB; got $($frame.Format)."
        }
        if ($frame.Metadata) {
            foreach ($query in '/app1/ifd/{ushort=274}','/ifd/{ushort=274}','/eXIf/ifd/{ushort=274}') {
                $orientation = $frame.Metadata.GetQuery($query)
                if ($orientation -and $orientation -ne 1) { throw "Unsupported EXIF orientation: $orientation" }
            }
        }
        $bitmap = [Windows.Media.Imaging.FormatConvertedBitmap]::new($frame,[Windows.Media.PixelFormats]::Bgr24,$null,0)
        $stride = $bitmap.PixelWidth * 3
        $pixels = [byte[]]::new($stride * $bitmap.PixelHeight)
        $bitmap.CopyPixels($pixels,$stride,0)
        [pscustomobject]@{
            Path=$full; Width=$bitmap.PixelWidth; Height=$bitmap.PixelHeight; Stride=$stride
            DpiX=$bitmap.DpiX; DpiY=$bitmap.DpiY; Pixels=$pixels
            Profiles=$frame.ColorContexts; ProfileHash=(Get-GradeProfile $frame)
        }
    } finally { $file.Dispose() }
}

function Save-GradePhoto {
    param(
        [Parameter(Mandatory)]$Photo,
        [Parameter(Mandatory)][byte[]]$Pixels,
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][Windows.Int32Rect]$PhotoRect,
        [Windows.Int32Rect[]]$ProtectRect=@()
    )
    $Path = [IO.Path]::GetFullPath($Path)
    if ([IO.Path]::GetExtension($Path) -ine '.png' -or $Path -ieq $Photo.Path -or [IO.File]::Exists($Path)) {
        throw "Output must be a new PNG file: $Path"
    }
    if ($Pixels.Length -ne $Photo.Pixels.Length -or [Object]::ReferenceEquals($Pixels,$Photo.Pixels)) {
        throw 'Pass a separately graded buffer with source dimensions.'
    }
    foreach ($r in @($PhotoRect)+$ProtectRect) {
        if ($r.Width -le 0 -or $r.Height -le 0 -or $r.X -lt 0 -or $r.Y -lt 0 -or
            $r.X+$r.Width -gt $Photo.Width -or $r.Y+$r.Height -gt $Photo.Height) {
            throw "Invalid source rectangle: $r"
        }
    }
    $stride=$Photo.Stride
    $width=$Photo.Width
    $height=$Photo.Height
    for ($y=0;$y -lt $height;$y++) {
        $start=$y*$stride
        if ($y -lt $PhotoRect.Y -or $y -ge $PhotoRect.Y+$PhotoRect.Height) {
            [Array]::Copy($Photo.Pixels,$start,$Pixels,$start,$stride)
        } else {
            $right=3*($PhotoRect.X+$PhotoRect.Width)
            [Array]::Copy($Photo.Pixels,$start,$Pixels,$start,3*$PhotoRect.X)
            [Array]::Copy($Photo.Pixels,($start+$right),$Pixels,($start+$right),($stride-$right))
        }
    }
    foreach ($r in $ProtectRect) {
        for ($y=$r.Y;$y -lt $r.Y+$r.Height;$y++) {
            $start=$y*$stride+3*$r.X
            [Array]::Copy($Photo.Pixels,$start,$Pixels,$start,3*$r.Width)
        }
    }
    $bitmap=[Windows.Media.Imaging.BitmapSource]::Create($width,$height,$Photo.DpiX,$Photo.DpiY,[Windows.Media.PixelFormats]::Bgr24,$null,$Pixels,$stride)
    $encoder=[Windows.Media.Imaging.PngBitmapEncoder]::new()
    $encoder.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($bitmap,$null,$null,$Photo.Profiles))
    $temp = [IO.Path]::Combine([IO.Path]::GetDirectoryName($Path),[IO.Path]::GetRandomFileName() + '.png')
    try {
        $file = [IO.File]::Open($temp,'CreateNew','Write','None')
        try { $encoder.Save($file) } finally { $file.Dispose() }
        Copy-GradeExif -Source $Photo.Path -Target $temp
        $file = [IO.File]::OpenRead($temp)
        try {
            $check=[Windows.Media.Imaging.PngBitmapDecoder]::new($file,'PreservePixelFormat,IgnoreColorProfile','None').Frames[0]
            if ($check.PixelWidth -ne $width -or $check.PixelHeight -ne $height -or
                [Math]::Abs($check.DpiX-$Photo.DpiX) -gt 0.03 -or [Math]::Abs($check.DpiY-$Photo.DpiY) -gt 0.03 -or
                (Get-GradeProfile $check) -ne $Photo.ProfileHash) {
                throw "PNG did not preserve size, DPI or primary ICC profile: $Path"
            }
            $decoded=[Windows.Media.Imaging.FormatConvertedBitmap]::new($check,[Windows.Media.PixelFormats]::Bgr24,$null,0)
            $row=[byte[]]::new($stride)
            for ($y=0;$y -lt $height;$y++) {
                $decoded.CopyPixels([Windows.Int32Rect]::new(0,$y,$width,1),$row,$stride,0)
                if (![PhotoPixelCheck]::Row($Pixels,($y*$stride),$row)) {
                    throw "PNG pixel mismatch in row $y"
                }
            }
        } finally { $file.Dispose() }
        [IO.File]::Move($temp,$Path)
    } finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
    [pscustomobject]@{Path=$Path; Width=$width; Height=$height; DpiX=$Photo.DpiX; DpiY=$Photo.DpiY; PixelsVerified=$true}
}
