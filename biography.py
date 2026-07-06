import os
import argparse
from mediafiles import create_media_file
from datetime import datetime

class Command:
    def __init__(self, name, required_attrs, handler):
        self.name = name
        self.required_attrs = required_attrs
        self.handler = handler

def handle_inspect_file(args):
    if not os.path.isfile(args.file):
        print(f"Error: '{args.file}' is not a valid file.")
        return
    print(f"Inspecting file: {args.file}...")
    media_file = create_media_file(args.file)
    print(f"{media_file}")
    for key, value in media_file.raw_metadata.items():
        print(f"{key:<50}: {value}")

def handle_inspect_folder(args):
    if not os.path.isdir(args.folder):
        print(f"Error: '{args.folder}' is not a valid folder.")
        return
    print(f"Inspecting folder: {args.folder}...")
    media_files = []
    for filename in os.listdir(args.folder):
        file_path = os.path.join(args.folder, filename)
        media_file = create_media_file(file_path)
        if media_file:
            media_files.append(media_file)
    media_files.sort(key=lambda mf: (mf.timestamp if mf.timestamp else datetime.min))
    print(f"{'Filename':70} {'Type':20} {'EXIF Timestamp':30} {'Camera Model':40} {'Suggested Filename':40}")
    print("-" * 200)
    suggested_filenames = set()
    at_least_one_duplicate = False
    for media_file in media_files:
        if media_file.suggested_filename in suggested_filenames:
            print(f"{media_file.fq_path:70} {media_file.media_type.name:20} {str(media_file.timestamp):30} {media_file.camera:40} {media_file.suggested_filename:40} DUPLICATE !!!")
            at_least_one_duplicate = True
        else:
            print(f"{media_file.fq_path:70} {media_file.media_type.name:20} {str(media_file.timestamp):30} {media_file.camera:40} {media_file.suggested_filename:40}")
        suggested_filenames.add(media_file.suggested_filename)

    # If --rename option is set, prompt user and rename files
    if hasattr(args, 'rename') and args.rename:

        if at_least_one_duplicate:
            print("Error: Duplicate suggested filenames found. Cannot rename files.")
            return

        confirm = input("Rename all files to suggested_filename? Type 'yes' to confirm: ")
        if confirm.strip().lower() == "yes":
            for media_file in media_files:
                if media_file.fq_path != media_file.suggested_filename:
                    try:
                        os.rename(media_file.fq_path, os.path.join(os.path.dirname(media_file.fq_path), media_file.suggested_filename))
                        print(f"Renamed: {media_file.fq_path} -> {media_file.suggested_filename}")
                    except Exception as e:
                        print(f"Error renaming {media_file.fq_path}: {e}")
            print("Files renamed.")
        else:
            print("No files were renamed.")

def main():

    commands = [
        Command("list", ["folder"], handle_inspect_folder),
        Command("inspect", ["file"], handle_inspect_file),
    ]

    parser = argparse.ArgumentParser(description="Biography Tools")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("list", help="List media files in given folder.")
    inspect_parser.add_argument("folder", help="Folder to list")
    inspect_parser.add_argument("--rename", action="store_true", help="Rename files to suggested_filename after listing")
    inspect_parser = subparsers.add_parser("inspect", help="Inspect given media file.")
    inspect_parser.add_argument("file", help="File to inspect")

    args = parser.parse_args()

    for cmd in commands:
        if args.command == cmd.name:
            missing = [attr for attr in cmd.required_attrs if not hasattr(args, attr)]
            if missing:
                print(f"Missing required attributes: {', '.join(missing)}")
                exit(1)
            cmd.handler(args)
            break

if __name__ == "__main__":
    main()