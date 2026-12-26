# Validation and error handling

Validation and error handling must be enforced at every system boundary. The frontend validates user input for usability, the API validates every request for correctness, and service-level checks reject malformed or oversized payloads before they reach business logic. The system must never trust the client, and user-facing errors must be clear, actionable and consistent.

## General principles

We do not use error messages for looks. They are a security measure: the user must be able to trust the product at every step.

The principles we apply:
  - Never trust the client's identity: always check the token issued at login.
  - Validate at every boundary.
  - Fail with a clear message, so the user can fix the problem.
  - Keep validation consistent between frontend and backend.
  - Log operational errors, but never log secrets or content.

## What is validated where

| Layer | What is validated | Method | Typical status |
| --- | --- | --- | --- |
| **UI** | required fields, password strength, matching fields | Zod | client-side only |
| **API** | request body, auth, path params, IDs | Pydantic / FastAPI | 400 / 401 / 404 / 422 |
| **File upload** | file type on `POST /file` and `POST /file/{type}`; size limit per file on `POST /file` | route code | 400 / 415; 413 from the gateway (see [File upload](#file-upload)) |
| **Queue / services** | agent payloads, message structure | Pydantic models | internal validation |
| **Installer** | Python version, Docker, ports, disk | preflight checks | clear install error |

### UI

A small example from the web client (`src/services/web-client/lib/auth/schemas.ts`, `baseRegisterSchema`):

```typescript
export const baseRegisterSchema = z
  .object({
    username: z
      .string()
      .min(1, 'Username is required'),
    password: z
      .string()
      .min(10, 'Password must be at least 10 characters')
      .regex(
        passwordRegex,
        'Password must include uppercase, lowercase, number, and special character'
      ),
    confirmPassword: z.string().min(1, 'Please confirm your password'),
  });

```

With Zod, the user must choose a password of at least 10 characters that follows the rules above.

Zod also checks that the two passwords match:

```typescript
export const registerSchema = baseRegisterSchema.refine(
  (data) => data.password === data.confirmPassword,
  { message: "Passwords don't match", path: ['confirmPassword'] }
);
```

### API

The API checks the same password rules again, so a client that skips the UI cannot bypass them (`src/services/mas/schemas/schemas.py`, `CreateUserRequest`):

```python
class CreateUserRequest(BaseModel):
    """User registration payload. Password is bcrypt-hashed before storage."""

    username: str
    password: str

    @field_validator("password")
    @classmethod
    def password_policy(cls, value: str) -> str:
        return check_password_policy(value)
```

The `field_validator` checks the password before the request goes any further. It rejects a password that lacks an uppercase letter, a lowercase letter, a digit or a special character. Depending on what fails, the API answers 400, 401, 404 or 422.

### File upload

The knowledge store has two upload routes, both in `src/services/knowledge-store/app/api/routes/file.py`. The web client uses the first one (`uploadDocumentsWithProgress` in `src/services/web-client/lib/knowledge-store/api.ts` posts to `/file`).

**`POST /file` (`upload_file`)** takes several files. Before processing any of them, it checks their filename extensions against `.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json` and `.log` (case-insensitive). If any extension is unsupported or missing, it returns HTTP 415 with the allowed types and stores none of the files in the request. This checks extensions, not file contents.

For each file in an accepted request, in this order:

1. It takes the extension from the file name.
2. It saves the file under `documents/<extension>/` (`save_file` in `app/api/utils.py`), after checking that the directory and filename are single path components and the resolved destination remains inside `documents/`.
3. It extracts the text (`extract_document`): PDF and DOCX get their own reader; any other extension is read as UTF-8 text, with undecodable bytes ignored.
4. It analyses the text and stores it in the index.

```python
    for file in files:
        try:
            doc_id = uuid.uuid4().hex
            logger.info(f"Processing file: {file.filename}, generated ID: {doc_id}")
            file_ext = file.filename.split(".")[-1].lower()
            doc_path = await save_file(file, file_ext)

            extracted = await extract_document(doc_path, file_ext)
            ...
        except Exception as e:
            logger.exception("Error processing uploaded file")
            responses.append(
                {"filename": file.filename, "error": "File processing failed. Check server logs."}
            )

    return responses
```

Before step 2 it checks the size of each file against `UPLOAD_MAX_FILE_BYTES` (20 MB by default, the same value as the corpus import limit). A file over the limit is not saved, read or indexed: its entry carries an `error` field with a short message that states the limit (`{"filename": ..., "error": "File too large (...). The limit is 20 MB per file."}`). If a file exceeds the limit or fails during processing, the answer is still HTTP 200, and the other files are processed and stored. The answer is 200 and not 413 on purpose: the web client treats any non-2xx answer as the failure of the whole batch. Processing failures return a generic message; the exception is logged server-side and is not included in the response.

**`POST /file/{type}` (`upload_file_to_text`)** takes one file and a `type` in the path. It checks the type before saving: `pdf`, `docx` and `image` are accepted, anything else gets 400 with the message `Invalid file type`.

```python
    if type not in {"pdf", "docx", "image"}:
        raise HTTPException(status_code=400, detail="Invalid file type")
    path = await save_file(file, type)
    if type == "pdf":
        extracted = pages_to_text(await pdf_pages(path))
    elif type == "docx":
        extracted = ExtractedText(await docx_to_text(path))
    else:
        extracted = pages_to_text(await image_pdf_pages(path), trailing_newline=False)
```

**Size.** `POST /file` refuses a file over `UPLOAD_MAX_FILE_BYTES` (20 MB by default) with a per-file `error` and HTTP 200, as described above. `POST /file/{type}` sets no size limit: `save_file` copies the whole stream to disk. The limits that exist:

- **MAS inline files** (files sent inside a task, `_build_files_payload` in `src/services/mas/tasks/routes.py`): 2 MB per file and 8 MB in total, after base64 decoding. Over that, MAS answers 413.
- **The gateway.** In the Docker stack the browser reaches the knowledge store through nginx (`/api/knowledge/` in `src/infra/nginx.conf.template` and `nginx-https.conf.template`). The templates do not set `client_max_body_size`, so nginx's built-in default applies (1 MB in the nginx documentation), and nginx itself answers 413 above it. This applies to every request through the gateway, not only uploads. Direct calls to the knowledge store on `127.0.0.1:8080` do not go through nginx.
- **Corpus import** (`src/services/knowledge-store/app/api/routes/corpus.py`) skips files over `CORPUS_MAX_FILE_BYTES` (20 MB by default) and files whose extension is not in `ALLOWED_EXTENSIONS`. It reports them as skipped; it does not answer 413.

### Queue / services

Internal validation checks the shape of every payload sent to the API. We use Pydantic models for this (`src/services/mas/schemas/schemas.py`, `TaskForm`):

```python
class TaskForm(BaseModel):
    """Task creation payload.

    The dispatcher honours ``mode``:

    - ``auto`` (default) — LLM router picks the agent; ``agent_id`` is ignored.
    - ``specific_agent`` — required ``agent_id`` is used verbatim; the dispatch
      will queue-on-busy if the worker is currently offline.
    - ``any_with_skill`` — first registered agent whose skills include
      ``skills_required[0]`` is selected (live agents preferred, seeded ones
      fall back).

    ``agent_id`` and ``mode`` are optional so older clients keep working.
    ``attached_files`` and ``inline_files`` are forwarded to the worker as a
    unified ``files`` array; both default to empty for backward compatibility.
    """

    demand: str
    conversation_id: int | None = None
    skills_required: list[str]
    agent_id: str | None = None
    mode: TaskMode | None = None
    attached_files: list[KnowledgeStoreFileRef] = []
    inline_files: list[InlineFile] = []
```

Pydantic checks that the request has the right structure and that each field has the right type: where a string is expected, the client must send a string. If it does not, the client gets a Pydantic validation error.

### Installer

The last kind of error comes from installation. The installer runs preflight checks, such as the Python version, before it changes anything (`installer/preflight.py`, `check_python`):

```python
def check_python(log: Log) -> None:
    log.step("1/6  Python")
    got = sys.version_info[:3]
    if got < MIN_PYTHON:
        raise InstallError(
            EXIT_PYTHON_TOO_OLD,
            f"Python {'.'.join(map(str, MIN_PYTHON))} or newer is required.",
            f"This interpreter is {'.'.join(map(str, got))} at {sys.executable}.",
            "Install Python 3.11+ from https://www.python.org/downloads/\n"
            "On Windows, tick 'Add python.exe to PATH' in the installer.\n"
            "Then run the START-HERE launcher again.",
        )
    log.ok(f"Python {'.'.join(map(str, got))}")
  ```

If the check passes, the installer goes on. If it fails, it prints a clear error with the steps to fix it and exits with the code `EXIT_PYTHON_TOO_OLD`.

The installer stores required runtime credentials in `src/infra/.env`, created with mode `0600` on POSIX before the secret values are written. It never writes those values to its log or event stream, and it withholds the generated administrator password from terminal output; the output only names the `.env` file where it is stored.

## Error format

The format depends on the service. Both services use FastAPI, but they wrap a plain error differently.

MAS keeps FastAPI's default: the message is in `detail`. For example (`src/services/mas/users/user_tool_functions.py`):

```json
{
  "detail": "Username already exists"
}
```

The knowledge store has its own handler for `HTTPException` (`handle_http_exception` in `src/services/knowledge-store/app/main.py`) that puts the message in `error`. For example, `POST /file/{type}` with an unknown type:

```json
{
  "error": "Invalid file type"
}
```

Neither service overrides FastAPI's validation errors, so a 422 has the same format in both:

```json
{
  "detail": [
    {
      "loc": ["body", "demand"],
      "msg": "Field required",
      "type": "missing"
    }
  ]
}
```

## Error codes

We use these status codes:

| Code | Usage | Example |
| --- | --- | --- |
| 400 | Invalid request | Unknown file type on `POST /file/{type}` |
| 401 | Missing or invalid authentication | JWT missing |
| 403 | Logged in but not allowed | A standard user tries an admin action |
| 404 | Resource not found | Unknown conversation or task |
| 409 | Conflict | The username is already taken |
| 413 | Payload too large | A MAS inline file over 2 MB, or 8 MB in total; any request over the gateway's body limit. A file over the limit on `POST /file` is the exception: it is a per-file `error` in a 200 answer |
| 422 | Invalid value or structure | Required field missing, wrong type |
| 500 | Unexpected internal error | An unexpected failure during execution |

When something fails, the details go to the log (`src/services/agent/app/agent_server/server.py`):

```python
    except Exception as e:
        ...
        logger.error(
            f"Task processing failed via HTTP: task_id={task.task_id}, error={str(e)}, "
            f"correlation_id={get_correlation_id()}",
            exc_info=True
        )
        raise
```

The rule: the user gets a short message that we wrote, which explains the problem without technical detail. The raw exception text belongs in the log, never in the response:

```text
str(e)
```

The Knowledge Store route handlers return generic error messages for unexpected failures and log server-side diagnostics without copying exception details into the response. Corpus status omits the absolute mount path and replaces exception details in job status with a generic reason. Remaining exception-text exposures are in MAS:

- `HTTPException(..., detail=...)` lines built from the exception in MAS `conversations/routes.py`, `tasks/routes.py`, `tasks/task_crud.py`, `users/routes.py` and `users/user_tool_functions.py`;
- task failure messages in MAS `tasks/routes.py` that add exception text to what the user sees.

Issue [#3](https://github.com/Horus-EIP/horus/issues/3) tracks the remaining MAS fixes.

## User messages

A good message is short and clear, and gives the details needed to fix the problem.

A good error message, from MAS (`_build_files_payload` in `src/services/mas/tasks/routes.py`):

```text
Inline file 'report.pdf' exceeds 2097152 bytes. Upload it to the knowledge store instead.
```

If the user has to do something, say what.

A bad error message, by comparison:
```text
Something went wrong.
```

## Correlation ID and logs

To trace an error and reproduce it, we need to know what happened around it:

```text
Request failed
method=POST
path=/task
status=500
correlation_id=8c4f...
```

Passwords, JWTs, API keys and document content must never be logged. We respect personal data.

Each request gets a correlation ID. The client may send it in `X-Request-ID` or `X-Correlation-ID`; if it sends neither, the server generates one (a UUID). MAS (`CorrelationIDMiddleware` in `src/services/mas/core/correlation_middleware.py`) and the knowledge store (`app/core/middleware.py`) both read `X-Request-ID` first, then `X-Correlation-ID`, and return the ID in both headers on the response. The ID helps the team trace a request and investigate an error. It does not identify the user and must never be used as a credential.

## PR checklist

Check these points in every pull request that adds or changes a route:

- [ ] Request body validated with Pydantic or equivalent
- [ ] Authentication and authorization checked
- [ ] Invalid input returns 422
- [ ] Missing authentication returns 401
- [ ] Forbidden action returns 403
- [ ] Missing resource returns 404
- [ ] Conflict and size-limit cases are handled
- [ ] Error message is actionable
- [ ] No password, token or document content is logged
- [ ] Error cases have automated tests
