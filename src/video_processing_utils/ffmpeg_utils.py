'''Video functions.

Video utility functions common to multiple commands.

'''

# System imports
import json
import logging
import os
import pathlib
import pprint
import tempfile

# External imports
import ffmpeg

# Local imports
from . import utils

logger = logging.getLogger(__name__)

codec_map = {
    'h265': {
        'codec': 'libx265',
        'types': 'video',
        'alias': ['h265','x265','av1','libx265','hevc','V_MPEGH/ISO/HEVC'],
    },
    'h264': {
        'codec': 'libx264',
        'types': 'video',
        'alias': ['h264','avc1','libx264'],
    },
}

def check_codec(filename: str, codec: str) -> bool:
    """Check code of input filename is of specified codec.

    Args:
        filename (str): Filename to check.
        codec (str): Codec to check

    Returns:
        bool: True if `filename` is of codec `codec`, false otherwise
    """
    fdata = fetch_file_data(filename)
    video_formats = list(map(
        lambda x: x['codec_name'],
        filter(lambda x: x['codec_type'] == 'video', fdata['streams']),
    ))

    codec_found = False
    for curr_name in video_formats:
        if curr_name in codec_map[codec]['alias']:
            codec_found = True
            break

    return codec_found

def fetch_file_metadata(filename: str) -> str:
    """Fetch the raw metadata from a file.

    This metadata is the user-defined parameters like title, genre, year,
    description and not technical details like codec, bitrate, etc.

    FFmpeg cli:
    ```
    ffmpeg -v error -i <filename> -f ffmetadata -
    ```

    Args:
        filename (str): Filename to read metadata from.

    Returns:
        str: metadata.
    """
    # See the comment in fetch_file_data() - '-v error' avoids a
    # UnicodeDecodeError from ffmpeg-python on files whose metadata tags get
    # truncated mid-character in the (otherwise unused) stderr info banner.
    cmd = ffmpeg.FFmpeg(executable=utils.ffmpeg_path()).option("v", "error").input(
            filename
        ).output(
            '-', {'f': 'ffmetadata'}
        )
    metadata_output = cmd.execute()

    return metadata_output


def fetch_file_data(filename: str) -> dict:
    """Fetch file data via ffprobe.

    FFmpeg cli:
    ```
    ffprobe -v error -print_format json -show_chapters -show_programs -show_streams -show_format <filename>
    ```

    Args:
        filename (str): Filename to read metadata from.

    Raises:
        ffmpeg.errors.FFmpegError: If ffprobe fails to read `filename`
            (missing file, unreadable/corrupt container, etc.).

    Returns:
        dict: Parsed ffprobe JSON output - chapters, format and stream info.
    """

    # '-v error' suppresses ffprobe's human-readable info banner on stderr -
    # we only need the JSON on stdout anyway. That banner truncates long
    # metadata tag values (e.g. a comment/title) at a fixed byte length with
    # no regard for UTF-8 character boundaries, which can leave a multi-byte
    # sequence cut in half; the ffmpeg-python library decodes stderr lines
    # strictly as UTF-8, so a file with such a tag would otherwise crash
    # this call with a UnicodeDecodeError instead of returning its metadata.
    cmd = ffmpeg.FFmpeg(executable=utils.ffmpeg_path("ffprobe")).option("v", "error").input(
        filename,
        print_format="json",
        show_chapters=None,
        show_format=None,
        show_programs=None,
        show_streams=None,
    )
    media_data = json.loads(cmd.execute())

    return media_data


def concat_ffmpeg_demuxer(input_files: list[str], output_file: str,
                          over_write=False, delete_input=False, print_progress=True) -> None:
    """Concatenate two video files together using ffmpeg demuxer.



    build a file with lines in the following format:
    file '<input #1>.mp4'
    file '<input #2>.mp4'

    assuming the file is called 'temp.txt' the ffmpeg command is the following:

    `ffmpeg -safe 0 -f concat -i temp.txt -c copy <output>.mp4`

    Add '-y' to the begining if overwrite is set.

    References:
    https://trac.ffmpeg.org/wiki/Concatenate
    https://ffmpeg.org/ffmpeg-formats.html#Metadata-1

    - Chapters:
    https://www.caseyliss.com/2021/1/26/joining-files-keeping-chapters-using-ffmpeg
    https://gist.github.com/cliss/53136b2c69526eeed561a5517b23cefa


    Random notes:
    https://superuser.com/questions/1699035/ffmpeg-extract-metadata
    https://stackoverflow.com/questions/9464617/retrieving-and-saving-media-metadata-using-ffmpeg
    https://stackoverflow.com/questions/11706049/converting-video-formats-and-copying-tags-with-ffmpeg/50580239#50580239
    https://superuser.com/questions/1691173/extracting-quicktime-mov-text-subtitles-with-ffmpeg
    https://superuser.com/questions/520510/combining-video-and-subtitle-files-as-one-video


    Example:
    ```
    import logging
    import video_processing_utils

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    video_processing_utils.concat_ffmpeg_demuxer(['A.mp4','B.mp4'],'Out.mp4')
    ```

    Args:
        input_files (list[str]): Input files, in the order they should be
            concatenated. Two or more required.
        output_file (str): Path to write the concatenated output to.
        over_write (bool, optional): Overwrite `output_file` if it already
            exists. Defaults to False.
        delete_input (bool, optional): Delete `input_files` once the
            concatenated output has been written successfully. Defaults to
            False.
        print_progress (bool, optional): Print ffmpeg's progress to stdout
            while concatenating. Defaults to True.
    """
    if len(input_files) <= 1:
        raise RuntimeError("Two or more files required to concat")

    with tempfile.NamedTemporaryFile(delete_on_close=False, delete=True, dir='.') as fp_filelist, \
         tempfile.NamedTemporaryFile(delete_on_close=False, delete=True, dir='.') as fp_metadata:

        # Read the metadata from the first file in the list and save it.
        metadata_output = fetch_file_metadata(input_files[0])
        media_data = fetch_file_data(input_files[0])

        logger.debug(f"Media data:\n{pprint.pformat(media_data['streams'])}")

        file_chapter_start = 0
        # Create the concat input file
        for curr_file in input_files:
            quoted_fname = curr_file
            fp_filelist.write(f"file '{quoted_fname}'\n".encode('utf-8'))

            # Check this file against the first file to ensure parameters match
            # Possibly look to move this off to its own function.
            curr_file_media_data = fetch_file_data(curr_file)
            # Test media_data against the curr_file_media_data
            fields_to_check = {
                'video': ['codec_type', 'codec_name', 'height', 'width'],
                'audio': ['codec_type', 'codec_name', 'channel_layout', 'sample_rate'],
            }
            for curr_stream in range(len(curr_file_media_data['streams'])):
                if curr_stream >= len(media_data['streams']):
                    # curr_file has more streams than the reference (first) file,
                    # e.g. an attached cover-art image the first file doesn't have.
                    logger.debug(
                        f"'{curr_file}' has more streams than the reference file " +
                        f"'{input_files[0]}', skipping compatibility check for " +
                        f"stream {curr_stream}"
                    )
                    continue

                stream_codec_type = media_data['streams'][curr_stream]['codec_type']
                if stream_codec_type not in fields_to_check:
                    # Streams we don't have a comparison defined for (e.g.
                    # subtitles, data, attachments) are left to ffmpeg rather
                    # than blocking the concat here.
                    logger.debug(
                        f"Skipping compatibility check for stream {curr_stream} " +
                        f"in '{curr_file}' (codec_type '{stream_codec_type}')"
                    )
                    continue

                stream_fields = fields_to_check[stream_codec_type]
                for curr_field in stream_fields:
                    if media_data['streams'][curr_stream].get(curr_field) != \
                        curr_file_media_data['streams'][curr_stream].get(curr_field):
                        raise RuntimeError(
                            f"Field '{curr_field}' in stream {curr_stream} does " +
                            f"not match in file {curr_file}: " +
                            f"{media_data['streams'][curr_stream].get(curr_field)}" +
                            " => " +
                            f"{curr_file_media_data['streams'][curr_stream].get(curr_field)}"
                        )

            # Insert main chapter data
            file_chapter_end = round(
                    file_chapter_start + float(
                    curr_file_media_data['format']['duration']
                ),
                3,
            )
            chapter_name = pathlib.Path(curr_file_media_data['format']['filename']).stem
            metadata_output += f"""
[CHAPTER]
TIMEBASE=1/1000
START={int(file_chapter_start * 1000)}
END={int(file_chapter_end * 1000)}
title={chapter_name}
""".encode()
            # Copy the chapters from the file if present.
            # offset by the file_chapter_start

            # No gap: the concat demuxer joins files back-to-back, so the next
            # chapter starts exactly where this one ends. (Previously added a
            # full extra second here per file, which drifted the chapter
            # markers further out of sync with the actual content on every
            # additional file concatenated.)
            file_chapter_start = file_chapter_end

        # Close the concat file
        fp_filelist.close()

        # Write the metadata file
        fp_metadata.write(metadata_output)
        fp_metadata.close()

        # Main concat call
        cmd = ffmpeg.FFmpeg(executable=utils.ffmpeg_path())

        if over_write is True:
            cmd = cmd.option('y')

        cmd = cmd.option(
                'v', 'error'
            ).option(
                'stats'
            ).option(
                'f','concat'
            ).option(
                'safe',0
            ).input(
                fp_filelist.name
            ).input(
                fp_metadata.name
            ).output(
                output_file,
                codec='copy',
                map_metadata='1',
            )

        @cmd.on("progress")
        def on_progress(progress: ffmpeg.Progress):
            if print_progress:
                print(progress, end="\r", flush=True)

        logger.debug(cmd.arguments)

        try:
            cmd.execute()
        except ffmpeg.errors.FFmpegError as exception:
            if print_progress:
                # The progress line above ends with '\r', not '\n' - print a
                # bare newline first so the error below doesn't overwrite its
                # front and leave its tail visible.
                print(flush=True)
            logger.error(f"A FFMpeg error has occured: {exception.__class__.__name__}")
            logger.error(f"- Message from ffmpeg: {exception.message}")
            logger.error(f"- Arguments to execute ffmpeg: {exception.arguments}")
            raise

        if print_progress:
            print(flush=True)

        if delete_input:
            # Only delete the inputs once we know the concat actually produced
            # a real output file - never delete source footage on the strength
            # of a failed/empty run.
            if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                for curr_file in input_files:
                    logger.info(f"Deleting input file: {curr_file}")
                    os.remove(curr_file)
            else:
                logger.error(
                    f"Output file '{output_file}' is missing or empty, " +
                    "not deleting input files"
                )

    return # Done
