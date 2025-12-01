import socket
import select
import os
import json

# config server
HOST = '0.0.0.0'
PORT = 65432
STORAGE_DIR = "server_files"

# bikin folder storage kalo belum ada
if not os.path.exists(STORAGE_DIR):
    os.makedirs(STORAGE_DIR)

def list_files(client_socket, username):
    """function buat ngelist file user"""
    try:
        all_entries = []
        if os.path.exists(STORAGE_DIR):
            for user in os.listdir(STORAGE_DIR):
                user_dir = os.path.join(STORAGE_DIR, user)
                if not os.path.isdir(user_dir):
                    continue
                try:
                    for filename in os.listdir(user_dir):
                        all_entries.append(f"{user}/{filename}")
                except Exception as inner_err:
                    # skip aja kalo error baca dir
                    print(f"skip dir {user}: {inner_err}")
        
        if not all_entries:
            client_socket.sendall(b"EMPTY")
        else:
            client_socket.sendall(",".join(all_entries).encode('utf-8'))
    except Exception as e:
        print(f"error list: {e}")
        client_socket.sendall(b"ERROR: Could not list files.")

def upload_file(client_socket, filename, filesize, username):
    """handle upload dari client"""
    try:
        # set blocking biar ga error pas terima data gede
        client_socket.setblocking(True) 
        
        user_dir = get_user_dir(username)
        filepath = os.path.join(user_dir, filename)
        client_socket.sendall(b"OK_TO_SEND")
        
        bytes_received = 0
        with open(filepath, 'wb') as f:
            while bytes_received < filesize:
                data = client_socket.recv(4096)
                if not data:
                    break
                f.write(data)
                bytes_received += len(data)
        
        print(f"file {filename} uploaded by {username}")
        client_socket.sendall(b"UPLOAD_SUCCESS")
    except Exception as e:
        print(f"upload fail: {e}")
        client_socket.sendall(b"ERROR: Upload failed.")
    finally:
        # balikin ke non-blocking buat select
        client_socket.setblocking(False)

def download_file(client_socket, requested_path, username):
    """handle download file"""
    try:
        client_socket.setblocking(True)

        cleaned_request = requested_path.strip()
        if not cleaned_request:
            client_socket.sendall(b"FILE_NOT_FOUND")
            return

        storage_abs = os.path.abspath(STORAGE_DIR)
        
        # cek path biar ga kena directory traversal attack
        contains_separator = any(sep in cleaned_request for sep in ("/", "\\"))

        if contains_separator:
            normalized_relative = os.path.normpath(cleaned_request).lstrip("\\/")
            if not normalized_relative or normalized_relative.startswith(".."):
                client_socket.sendall(b"FILE_NOT_FOUND")
                return
            target_path = os.path.abspath(os.path.join(storage_abs, normalized_relative))
            base_dir = storage_abs
        else:
            user_dir = os.path.abspath(get_user_dir(username))
            normalized_relative = os.path.normpath(cleaned_request)
            if normalized_relative.startswith(".."):
                client_socket.sendall(b"FILE_NOT_FOUND")
                return
            target_path = os.path.abspath(os.path.join(user_dir, normalized_relative))
            base_dir = user_dir

        if not target_path.startswith(base_dir):
            client_socket.sendall(b"FILE_NOT_FOUND")
            return

        if os.path.exists(target_path) and os.path.isfile(target_path):
            filesize = os.path.getsize(target_path)
            client_socket.sendall(f"FILE_FOUND {filesize}".encode('utf-8'))
            
            with open(target_path, 'rb') as f:
                while True:
                    bytes_read = f.read(4096)
                    if not bytes_read:
                        break
                    client_socket.sendall(bytes_read)
            
            print(f"sent {target_path} to {username}")
        else:
            client_socket.sendall(b"FILE_NOT_FOUND")
    except Exception as e:
        print(f"download error: {e}")
    finally:
        client_socket.setblocking(False)

def delete_file(client_socket, filename, username):
    try:
        user_dir = get_user_dir(username)
        filepath = os.path.join(user_dir, filename)
        if os.path.exists(filepath):
            os.remove(filepath)
            client_socket.sendall(b"DELETE_SUCCESS")
            print(f"deleted {filename} from {username}")
        else:
            client_socket.sendall(b"FILE_NOT_FOUND")
    except Exception as e:
        print(f"delete error: {e}")
        client_socket.sendall(b"ERROR: Delete failed.")


# setup database user json
USERS_FILE = "users.json"

def load_users():
    """load user dari json, kalo ga ada bikin default"""
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"err load json: {e}")
            # default users buat fallback
            default_users = {
                "thendy": "12345",
                "excell": "12345"
            }
            save_users(default_users)
            return default_users
    else:
        # init default user
        default_users = {
            "thendy": "12345",
            "excell": "12345"
        }
        save_users(default_users)
        return default_users

def save_users(users_dict):
    try:
        with open(USERS_FILE, 'w') as f:
            json.dump(users_dict, f, indent=4)
    except Exception as e:
        print(f"gagal save user: {e}")

# nyimpen session socket yg login
clients_authenticated = {}

def ensure_user_dir(username):
    user_dir = os.path.join(STORAGE_DIR, username)
    if not os.path.exists(user_dir):
        os.makedirs(user_dir)
        print(f"dir created for {username}")
    return user_dir

def get_user_dir(username):
    return ensure_user_dir(username)


# main program start
server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server_socket.setblocking(False) # wajib buat select
server_socket.bind((HOST, PORT))
server_socket.listen()

sockets_list = [server_socket]
clients = {} 

print(f"server listening on {HOST}:{PORT}")

try:
    while True:
        read_sockets, _, exception_sockets = select.select(sockets_list, [], sockets_list)

        for notified_socket in read_sockets:
            if notified_socket == server_socket:
                client_socket, client_address = server_socket.accept()
                sockets_list.append(client_socket)
                clients[client_socket] = client_address
                
                # set default belum login
                clients_authenticated[client_socket] = None
                print(f"new connection: {client_address}")
            
            else:
                try:
                    message = notified_socket.recv(1024).decode('utf-8')
                    if not message:
                        print(f"closed: {clients[notified_socket]}")
                        sockets_list.remove(notified_socket)
                        del clients[notified_socket]
                        
                        # cleanup auth data
                        del clients_authenticated[notified_socket]
                        continue

                    parts = message.split()
                    command = parts[0].upper()
                    
                    # handling command
                    if command == "REGISTER":
                        if len(parts) < 3:
                            notified_socket.sendall(b"REGISTER_FAILED")
                            continue
                        username = parts[1]
                        password = parts[2]
                        
                        users = load_users()
                        
                        if username in users:
                            notified_socket.sendall(b"REGISTER_FAILED")
                            print(f"reg fail: user {username} exists")
                        else:
                            users[username] = password
                            save_users(users)
                            ensure_user_dir(username)
                            notified_socket.sendall(b"REGISTER_SUCCESS")
                            print(f"reg success: {username}")
                    
                    elif command == "LOGIN":
                        if len(parts) < 3:
                            notified_socket.sendall(b"LOGIN_FAILED")
                            continue
                        username = parts[1]
                        password = parts[2]
                        
                        users = load_users()
                        
                        if users.get(username) == password:
                            clients_authenticated[notified_socket] = username
                            ensure_user_dir(username)
                            notified_socket.sendall(b"LOGIN_SUCCESS")
                            print(f"login ok: {username}")
                        else:
                            notified_socket.sendall(b"LOGIN_FAILED")
                            print(f"login fail: {username}")
                    
                    # command yang butuh login
                    elif clients_authenticated.get(notified_socket) is not None:
                        username = clients_authenticated[notified_socket]
                        print(f"cmd '{command}' from {username}")

                        if command == "LIST":
                            list_files(notified_socket, username)
                        elif command == "UPLOAD":
                            upload_file(notified_socket, parts[1], int(parts[2]), username)
                        elif command == "DOWNLOAD":
                            download_file(notified_socket, parts[1], username)
                        elif command == "DELETE":
                            delete_file(notified_socket, parts[1], username)
                            
                    else:
                        notified_socket.sendall(b"ERROR: Anda harus login dulu.")
                        print(f"rejected cmd '{command}' (not logged in)")
                        
                except Exception as e:
                    print(f"exception: {e}")
                    sockets_list.remove(notified_socket)
                    
                    if notified_socket in clients:
                        del clients[notified_socket]
                    if notified_socket in clients_authenticated:
                        del clients_authenticated[notified_socket]

except KeyboardInterrupt:
    print("server stop.")
finally:
    server_socket.close()