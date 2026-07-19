<h1>Secure E-Commerce Platform</h1>

<h2>Features Overview</h2>

<h3>Customer Features</h3>
<ul>
  <li>Browse and search products</li>
  <li>View product details</li>
  <li>Purchase items (account required)</li>
  <li>Leave product reviews with formatting support</li>
  <li>Upload product images</li>
</ul>

<h3>Seller Features</h3>
<ul>
  <li>Upgrade from user to seller</li>
  <li>Create and edit product listings</li>
  <li>View transaction history for listed products</li>
</ul>

<h3>Admin Features</h3>
<ul>
  <li>Manage all user accounts</li>
  <li>Create and manage product listings</li>
</ul>

<h3>Analytics & Logging</h3>
<ul>
  <li>Explicit GDPR-aligned user consent</li>
  <li>Activity logging with integrity verification</li>
  <li>Minimal and justified data collection</li>
</ul>

<hr>

<h2>Security Features Summary</h2>

<table>
  <tr>
    <th>Security Feature</th>
    <th>Implementation</th>
    <th>Purpose / Summary</th>
  </tr>

  <tr>
    <td>Password Management</td>
    <td>Bcrypt hashing, strong policies</td>
    <td>Protects stored credentials from breaches</td>
  </tr>

  <tr>
    <td>Authentication Security</td>
    <td>Session renewal, MFA support</td>
    <td>Ensures secure authentication</td>
  </tr>

  <tr>
    <td>Session Cookie Protection</td>
    <td>Secure, HttpOnly, SameSite=Lax</td>
    <td>Prevents cookie theft & CSRF</td>
  </tr>

  <tr>
    <td>HSTS</td>
    <td>Enabled (1-year max-age)</td>
    <td>Forces HTTPS, stops MITM/downgrade attacks</td>
  </tr>

  <tr>
    <td>Content Security Policy (CSP)</td>
    <td>Nonce-based, strict-dynamic scripts</td>
    <td>Prevents XSS attacks</td>
  </tr>

  <tr>
    <td>X-Frame-Options</td>
    <td>DENY</td>
    <td>Prevents clickjacking</td>
  </tr>

  <tr>
    <td>Referrer-Policy</td>
    <td>no-referrer</td>
    <td>Prevents leaking sensitive URLs</td>
  </tr>

  <tr>
    <td>Permissions-Policy</td>
    <td>Disables camera, mic, geolocation</td>
    <td>Restricts dangerous browser APIs</td>
  </tr>

  <tr>
    <td>X-Content-Type-Options</td>
    <td>nosniff</td>
    <td>Prevents MIME spoofing</td>
  </tr>

  <tr>
    <td>Cross-Origin Policies</td>
    <td>COOP, COEP, CORP</td>
    <td>Prevents cross-origin leaks & embedding attacks</td>
  </tr>

  <tr>
    <td>Cache-Control</td>
    <td>no-store on login/MFA pages</td>
    <td>Prevents caching credentials</td>
  </tr>

  <tr>
    <td>Host Header Validation</td>
    <td>_host_check()</td>
    <td>Blocks Host Header Injection</td>
  </tr>

  <tr>
    <td>Rate Limiting</td>
    <td>200/hr global, 5/min sensitive</td>
    <td>Prevents brute-force attacks</td>
  </tr>

  <tr>
    <td>CSRF Protection</td>
    <td>CSRF tokens on POST forms</td>
    <td>Prevents unauthorized cross-site actions</td>
  </tr>

  <tr>
    <td>Input Validation & Output Encoding</td>
    <td>Jinja auto-escaping, no raw HTML</td>
    <td>Prevents injection & XSS</td>
  </tr>

  <tr>
    <td>URL Generation Safety</td>
    <td>All routes use url_for()</td>
    <td>Prevents path traversal issues</td>
  </tr>

  <tr>
    <td>No Inline JavaScript</td>
    <td>No inline events; all scripts use nonce</td>
    <td>Strong CSP protection, blocks inline XSS</td>
  </tr>

  <tr>
    <td>Local JS/CSS Only</td>
    <td>No external CDNs</td>
    <td>Prevents supply-chain injection</td>
  </tr>

  <tr>
    <td>Secure File Uploading</td>
    <td>MIME/type validation, size limits</td>
    <td>Blocks malicious file uploads</td>
  </tr>

  <tr>
    <td>Role-Based Access Control</td>
    <td>User → Seller → Admin</td>
    <td>Prevents unauthorized access</td>
  </tr>

  <tr>
    <td>TOTP Multi-Factor Authentication</td>
    <td>Time-based one-time codes</td>
    <td>Adds second authentication layer</td>
  </tr>

  <tr>
    <td>Data-at-Rest Security</td>
    <td>Encrypted sensitive files</td>
    <td>Protects data on disk</td>
  </tr>

  <tr>
    <td>Database Query Protection</td>
    <td>ORM parameterized queries</td>
    <td>Prevents SQL injection</td>
  </tr>

  <tr>
    <td>Secure Error Handling</td>
    <td>Generic messages, secure logs</td>
    <td>Prevents information leakage</td>
  </tr>

  <tr>
    <td>Integrity-Checked Logging</td>
    <td>Hash-chained logs</td>
    <td>Prevents tampering</td>
  </tr>

  <tr>
    <td>GDPR-Aligned Analytics</td>
    <td>Explicit user consent</td>
    <td>Ensures privacy compliance</td>
  </tr>

</table>

<hr>

<h2>⚠️ Important Note for Evaluators (Running the Project)</h2>

<p>
This project does <strong>not</strong> include the <code>.env</code> file in the repository because it contains
sensitive information such as secret keys, encryption keys, and seeded admin/seller credentials.
For security reasons, these values must never be committed to GitHub.
</p>

<p>
The application <strong>requires</strong> these environment variables to run. If they are missing,
Flask will intentionally raise an error (e.g., <code>RuntimeError: SECRET_KEY must be set in environment!</code>).
This is expected behaviour and prevents insecure execution.
</p>

<h3>📄 Create a .env File</h3>

<p>Create a file named <code>.env</code> in the project root and add the following:</p>

<pre>
SECRET_KEY=&lt;your-generated-secret-key&gt;
DB_ENCRYPTION_KEY=&lt;your-generated-mfa-key&gt;
DATABASE_URL=sqlite:///instance/app.db
UPLOAD_FOLDER=static/uploads
SELLER_UPGRADE_FEE=10.0
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=AdminPassword123!
DEMO_SELLER_EMAIL=seller@example.com
DEMO_SELLER_PASSWORD=SellerPassword123!
</pre>

<hr>

<h3>🔑 Generate Required Security Keys</h3>

<p><strong>1. Generate the Flask SECRET_KEY</strong></p>

<pre>
python3 - << 'EOF'
import secrets
print(secrets.token_urlsafe(32))
EOF
</pre>

<p><strong>2. Generate the MFA Recovery Encryption Key</strong></p>

<pre>
python3 - << 'EOF'
import os, base64
print(base64.urlsafe_b64encode(os.urandom(32)).decode())
EOF
</pre>

<p>
Copy the generated values into the corresponding fields in your <code>.env</code> file.
</p>

<hr>

<h3>🚀 Run the Application</h3>

<pre>
pip install -r requirements.txt
flask run
</pre>

<p>
Once the <code>.env</code> file is present and contains the required keys, the application will
run normally. Without it, Flask will stop execution to prevent insecure defaults—
this is intentional and part of the assessed security design.
</p>

<hr>

<h3>🔒 Why the .env File Is Not Included</h3>
<ul>
  <li>It contains secret keys and account credentials.</li>
  <li>Committing it would expose passwords and encryption keys publicly.</li>
  <li>This project follows industry-standard secure development practices.</li>
  <li>The README provides everything needed to recreate the file safely.</li>
</ul>

<p>
This ensures that the system remains secure while still being fully runnable by evaluators.
</p>


<hr>

<h2>Licence</h2>
<p>
This project is provided for academic purposes as part of the
<strong>Amazing Bargain Central Ltd. coursework.</strong>
</p>
