
import cv2

# Sentinel AI - Camera Node Testing
# Initial testing with laptop webcam

CAMERA_ID = 0

def start_camera():

    camera = cv2.VideoCapture(CAMERA_ID, cv2.CAP_DSHOW)

    if not camera.isOpened():
        print("[ERROR] Camera could not be opened.")
        print("Check camera connection or camera permissions.")
        return

    print("[SENTINEL AI] Camera connected!")
    print("[SENTINEL AI] Starting live video...")

    while True:

        success, frame = camera.read()

        if not success:
            print("[ERROR] Unable to receive camera frame.")
            break

        cv2.putText(
            frame,
            "SENTINEL AI - CAM 01",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

        cv2.imshow("Sentinel AI | Camera 01", frame)

        # Press Q to close the camera
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    camera.release()
    cv2.destroyAllWindows()

    print("[SENTINEL AI] Camera disconnected.")


if __name__ == "__main__":
    start_camera()

