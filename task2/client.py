import requests
import time

def simulate_customer():
    print("=== Customer Simulation Started ===")
    
    # 1. Send to /in
    r = requests.post("http://127.0.0.1:8000/recaptcha/in")
    task_id = r.json()["task_id"]
    print(f"Task ID received: {task_id}")

    # 2. Poll /res
    for i in range(40):
        time.sleep(2)
        res = requests.get(f"http://127.0.0.1:8000/recaptcha/res/{task_id}")
        data = res.json()
        
        print(f"[{i+1}/40] Status: {data['status']}")
        if data["status"] != "processing":
            print("\n✅ Token received!")
            print("Token:", data.get("token"))
            print("You can now use this token to submit forms / scrape protected sites.")
            break
    else:
        print("Timeout")

if __name__ == "__main__":
    simulate_customer()