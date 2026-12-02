@@
     def can_transition_to(self, new_status: DownloadStatus) -> bool:
         """Check if a status transition is valid."""
         current = self.status

         # Always allow cancellation
         if new_status == DownloadStatus.CANCELLED:
             return current != DownloadStatus.CANCELLED and current != DownloadStatus.VERIFIED

         # Valid transitions
-        transition_map = {
-            DownloadStatus.PENDING: [DownloadStatus.DOWNLOADING, DownloadStatus.CANCELLED],
-            DownloadStatus.DOWNLOADING: [DownloadStatus.VERIFYING, DownloadStatus.FAILED, DownloadStatus.PAUSED, DownloadStatus.CANCELLED],
-            DownloadStatus.PAUSED: [DownloadStatus.DOWNLOADING, DownloadStatus.CANCELLED],
-            DownloadStatus.VERIFYING: [DownloadStatus.VERIFIED, DownloadStatus.FAILED],
-        }
-
-        return new_status in transition_map.get(current, [])
+        transition_map = {
+            DownloadStatus.PENDING: [DownloadStatus.DOWNLOADING, DownloadStatus.CANCELLED],
+            DownloadStatus.DOWNLOADING: [DownloadStatus.VERIFYING, DownloadStatus.FAILED, DownloadStatus.PAUSED, DownloadStatus.CANCELLED, DownloadStatus.COMPLETED],
+            DownloadStatus.PAUSED: [DownloadStatus.DOWNLOADING, DownloadStatus.CANCELLED],
+            DownloadStatus.VERIFYING: [DownloadStatus.VERIFIED, DownloadStatus.FAILED],
+            DownloadStatus.COMPLETED: [DownloadStatus.VERIFYING],
+        }
+
+        return new_status in transition_map.get(current, [])
*** End Patch