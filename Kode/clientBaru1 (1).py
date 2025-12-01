import socket
import os
import sys

# config client
SERVER_IP = "192.168.8.130" 
SERVER_PORT = 65432
DOWNLOAD_FOLDER = "terdownload" 

# fungsi buat liat file yg udh didownload di laptop sendiri
def view_local_downloads(folder_name):
    local_path = os.path.join(os.getcwd(), folder_name)
    
    if not os.path.exists(local_path):
        print(f"\nfolder '{folder_name}' belum ada, download dulu gih.")
        return
        
    files = [f for f in os.listdir(local_path) if os.path.isfile(os.path.join(local_path, f))]
    
    if not files:
        print(f"\nfolder '{folder_name}' masih kosong.")
    else:
        print(f"\n--- file di folder '{folder_name}' ---")
        for i, filename in enumerate(files, 1):
            try:
                size_bytes = os.path.getsize(os.path.join(local_path, filename))
                # convert size biar enak dibaca
                if size_bytes > 1024 * 1024:
                    size_display = f"{size_bytes / (1024 * 1024):.2f} MB"
                elif size_bytes > 1024:
                    size_display = f"{size_bytes / 1024:.2f} KB"
                else:
                    size_display = f"{size_bytes} bytes"
                print(f"{i}. {filename} ({size_display})")
            except:
                print(f"{i}. {filename} (ukuran unknown)")
        print("-" * 30)

def attempt_register(s):
    """handle register user baru"""
    try:
        u = input("username baru: ")
        p = input("password baru: ") 
        
        # kirim command REG (singkat)
        s.sendall(f"REG {u} {p}".encode('utf-8'))
        
        resp = s.recv(1024).decode('utf-8')
        
        if resp == "REG_OK":
            print("\nregister sukses, gas login.")
            return True 
        else:
            print("\nregister gagal, username udah dipake kayaknya.")
            return False 
            
    except Exception as e:
        print(f"error reg: {e}")
        return False

def attempt_login(s):
    """handle login user"""
    try:
        u = input("username: ")
        p = input("password: ") 
        
        # kirim command AUTH
        s.sendall(f"AUTH {u} {p}".encode('utf-8'))
        
        resp = s.recv(1024).decode('utf-8')
        
        if resp == "AUTH_OK":
            print(f"\nlogin sukses! welcome {u}")
            return True
        else:
            print("\nlogin gagal, cek lagi user/pass nya.")
            return False
            
    except Exception as e:
        print(f"error login: {e}")
        return False

def show_progress(current, total, prefix=""):
    """bikin progress bar"""
    if total == 0:
        percent = 100.0
    else:
        percent = (current / total) * 100.0
    
    bar_len = 30
    filled = int(bar_len * current / total) if total > 0 else bar_len
    bar = '█' * filled + '-' * (bar_len - filled)
    
    print(f"\r{prefix}[{bar}] {percent:.2f}%", end='', flush=True)
    
    if current >= total:
        print()

def list_files(s):
    """minta list file ke server (LS)"""
    s.sendall(b"LS")
    data = s.recv(4096).decode('utf-8')
    
    if data == "NULL":
        print("[server kosong melompong]")
    elif data.startswith("ERR"):
        print(f"[server error: {data}]")
    else:
        print("file yang ada di server:")
        # server kirim pake separator pipe '|'
        entries = [e.strip() for e in data.split("|") if e.strip()]
        
        for entry in entries:
            # format dari server: [user]::filename
            if "::" in entry:
                print(f"- {entry}")
            else:
                print(f"- {entry}")

def upload_file(s):
    """upload file (PUT)"""
    filepath = input("file yg mau diupload (cth: tugas.txt): ")
    
    if not os.path.exists(filepath):
        print(f"ga nemu file '{filepath}' di folder ini.")
        return

    filesize = os.path.getsize(filepath)
    filename = os.path.basename(filepath)
    
    # kirim command PUT
    s.sendall(f"PUT {filename} {filesize}".encode('utf-8'))
    
    # tunggu sinyal READY
    resp = s.recv(1024).decode('utf-8')
    if resp != "READY":
        print(f"server nolak: {resp}")
        return
        
    print(f"otw kirim {filename} ({filesize} bytes)...")
    try:
        sent = 0
        with open(filepath, 'rb') as f:
            while True:
                chunk = f.read(4096)
                if not chunk:
                    break
                s.sendall(chunk)
                sent += len(chunk)
                show_progress(sent, filesize, prefix="uploading: ")
        
        # tunggu konfirmasi akhir
        final_resp = s.recv(1024).decode('utf-8')
        if final_resp == "PUT_OK":
            print(f"sukses upload '{filename}'.")
        else:
            print(f"gagal upload: {final_resp}")
            
    except Exception as e:
        print(f"\nputus koneksi pas upload: {e}")

def download_file(s):
    """download file (GET)"""
    # user perlu input path lengkap yg didapet dari LIST, misal: [thendy]::gambar.png
    # tapi server nerimanya path relative, jadi kita kirim apa adanya atau parsing dikit
    # biar gampang, kita minta user input nama file aja atau path sesuai tampilan LS
    
    req_path = input("path file (copas dari list, misal user/file.txt): ").strip()
    if not req_path:
        print("kosong woi.")
        return
        
    # server support format folder/file
    # kalo input user formatnya [user]::file, kita ubah jadi user/file biar server ngerti
    # (karena server tadi pake os.path.join)
    if "::" in req_path:
        req_path = req_path.replace("[", "").replace("]::", "/")
    
    s.sendall(f"GET {req_path}".encode('utf-8'))
    
    # baca header response
    resp = s.recv(1024).decode('utf-8')
    
    if resp == "404":
        print(f"file '{req_path}' ga ada di server (404).")
        return
    elif resp == "403":
        print("forbidden (403).")
        return
    elif not resp.startswith("FOUND"):
        print(f"response aneh: {resp}")
        return
        
    try:
        _, size_str = resp.split()
        filesize = int(size_str)
        print(f"file ketemu, size: {filesize} bytes. donlod skuy...")
        
        recvd = 0
        local_name = os.path.basename(req_path)
        if not local_name: local_name = "downloaded_result"
        
        dl_dir = os.path.join(os.getcwd(), DOWNLOAD_FOLDER) 
        os.makedirs(dl_dir, exist_ok=True)
        
        local_path = os.path.join(dl_dir, local_name)
        
        with open(local_path, 'wb') as f:
            while recvd < filesize:
                rem = filesize - recvd
                chunk_size = 4096 if rem > 4096 else rem
                
                data = s.recv(chunk_size)
                if not data:
                    break
                f.write(data)
                recvd += len(data)
                show_progress(recvd, filesize, prefix="downloading: ")
        
        print(f"selesai. saved to: {local_path}")
        
    except Exception as e:
        print(f"\nerror pas download: {e}")
        if 'local_path' in locals() and os.path.exists(local_path):
            os.remove(local_path)

def delete_file(s):
    """hapus file (RM)"""
    fname = input("nama file di folder lu yg mau dihapus: ")
    s.sendall(f"RM {fname}".encode('utf-8'))
    
    resp = s.recv(1024).decode('utf-8')
    
    if resp == "RM_OK":
        print(f"file '{fname}' angus.")
    elif resp == "404":
        print("file ga nemu.")
    else:
        print(f"gagal hapus: {resp}")

def main():
    # konek server dulu
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect((SERVER_IP, SERVER_PORT))
        print(f"connected to {SERVER_IP}:{SERVER_PORT}")
    except Exception as e:
        print(f"gagal konek: {e}")
        return

    # menu pre-login
    while True:
        print("\n=== MENU AWAL ===")
        print("1. Login")
        print("2. Register")
        print("3. Cabut")
        
        c = input("pilih (1-3): ")
        
        if c == '1':
            if attempt_login(s):
                break 
            else:
                continue
        elif c == '2':
            attempt_register(s)
            continue
        elif c == '3':
            s.close()
            print("bye.")
            return
        else:
            print("pilihan ngaco.")
    
    # menu utama setelah login
    while True:
        print("\n=== MENU UTAMA ===")
        print("1. List file server (LS)")
        print("2. Upload (PUT)")
        print("3. Download (GET)")
        print("4. Hapus (RM)")
        print("5. Cek file download lokal") 
        print("6. Keluar") 
        
        c = input("pilih (1-6): ")
        
        try:
            if c == '1':
                list_files(s)
            elif c == '2':
                upload_file(s)
            elif c == '3':
                download_file(s)
            elif c == '4':
                delete_file(s)
            elif c == '5': 
                view_local_downloads(DOWNLOAD_FOLDER)
            elif c == '6': 
                break
            else:
                print("ga valid bro.")
        except Exception as e:
            print(f"error koneksi: {e}")
            break

    s.close()
    print("closed connection.")

if __name__ == "__main__":
    main()