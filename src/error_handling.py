"""
Consistent Error Handling for AI Inventory Intelligence Platform.

Provides a unified exception hierarchy, error context, and handling utilities
for consistent error reporting across all modules.
"""
from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, TypeVar, Union

log = logging.getLogger("error_handling")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class ErrorSeverity(Enum):
    """Error severity levels."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ErrorCategory(Enum):
    """Error categories for classification."""
    CONFIGURATION = "configuration"
    DATA_ACCESS = "data_access"
    DATA_VALIDATION = "data_validation"
    MODEL_LOADING = "model_loading"
    CALCULATION = "calculation"
    UI_RENDERING = "ui_rendering"
    NETWORK = "network"
    PERMISSION = "permission"
    UNKNOWN = "unknown"


class AppError(Exception):
    """Base application exception with structured error information."""

    def __init__(
        self,
        message: str,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
        context: Optional[str] = None
    ):
        super().__init__(message)
        self.message = message
        self.category = category
        self.severity = severity
        self.details = details or {}
        self.cause = cause
        self.context = context
        self.timestamp = datetime.utcnow().isoformat()
        self._traceback = traceback.format_exc() if cause else None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging/serialization."""
        return {
            "error_type": self.__class__.__name__,
            "error_message": self.message,
            "category": self.category.value,
            "severity": self.severity.value,
            "details": self.details,
            "context": self.context,
            "timestamp": self.timestamp,
            "cause": str(self.cause) if self.cause else None,
            "traceback": self._traceback
        }

    def log(self, logger: Optional[logging.Logger] = None):
        """Log the error with appropriate level."""
        target_log = logger or log
        level = {
            ErrorSeverity.DEBUG: logging.DEBUG,
            ErrorSeverity.INFO: logging.INFO,
            ErrorSeverity.WARNING: logging.WARNING,
            ErrorSeverity.ERROR: logging.ERROR,
            ErrorSeverity.CRITICAL: logging.CRITICAL
        }.get(self.severity, logging.ERROR)

        target_log.log(level, f"[{self.category.value}] {self.message}", extra=self.to_dict())


class ConfigurationError(AppError):
    """Configuration-related errors."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.CONFIGURATION, **kwargs)


class DataAccessError(AppError):
    """Data access layer errors."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.DATA_ACCESS, **kwargs)


class DataValidationError(AppError):
    """Data validation errors."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.DATA_VALIDATION, severity=ErrorSeverity.WARNING, **kwargs)


class ModelLoadingError(AppError):
    """Model loading errors."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.MODEL_LOADING, **kwargs)


class CalculationError(AppError):
    """Calculation/computation errors."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.CALCULATION, **kwargs)


class UIRenderingError(AppError):
    """UI rendering errors (non-fatal, degraded experience)."""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, category=ErrorCategory.UI_RENDERING, severity=ErrorSeverity.WARNING, **kwargs)


@dataclass
class ErrorContext:
    """Context for error handling operations."""
    operation: str
    module: str
    item_ids: Optional[List[str]] = None
    parameters: Optional[Dict[str, Any]] = None
    user_id: Optional[str] = None
    session_id: Optional[str] = None


def handle_errors(
    category: ErrorCategory = ErrorCategory.UNKNOWN,
    severity: ErrorSeverity = ErrorSeverity.ERROR,
    default_return: Any = None,
    reraise: bool = False,
    log_errors: bool = True
):
    """
    Decorator for consistent error handling.

    Args:
        category: Error category for classification
        severity: Error severity level
        default_return: Value to return on error (if not reraising)
        reraise: Whether to re-raise the exception after logging
        log_errors: Whether to log the error
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except AppError:
                # Already structured, just log and optionally reraise
                if log_errors:
                    log.exception(f"AppError in {func.__name__}")
                if reraise:
                    raise
                return default_return
            except Exception as e:
                # Wrap unstructured exceptions
                app_error = AppError(
                    message=f"{func.__name__}: {str(e)}",
                    category=category,
                    severity=severity,
                    cause=e,
                    context=f"Function: {func.__name__}, Module: {func.__module__}"
                )
                if log_errors:
                    app_error.log()
                if reraise:
                    raise app_error from e
                return default_return
        return wrapper
    return decorator


def safe_execute(
    func: Callable,
    *args,
    error_context: Optional[ErrorContext] = None,
    default_return: Any = None,
    error_message: Optional[str] = None,
    **kwargs
) -> Any:
    """
    Execute a function with structured error handling.

    Args:
        func: Function to execute
        *args: Positional arguments
        error_context: Optional context for error reporting
        default_return: Default value on error
        error_message: Custom error message prefix
        **kwargs: Keyword arguments

    Returns:
        Function result or default_return on error
    """
    try:
        return func(*args, **kwargs)
    except AppError as e:
        if error_context:
            e.details.update({
                "operation": error_context.operation,
                "module": error_context.module,
                "item_ids": error_context.item_ids,
                "parameters": error_context.parameters
            })
        e.log()
        return default_return
    except Exception as e:
        app_error = AppError(
            message=f"{error_message or func.__name__}: {str(e)}",
            category=ErrorCategory.UNKNOWN,
            severity=ErrorSeverity.ERROR,
            cause=e,
            context=f"Function: {func.__name__}, Module: {func.__module__}"
        )
        if error_context:
            app_error.details.update({
                "operation": error_context.operation,
                "module": error_context.module,
                "item_ids": error_context.item_ids,
                "parameters": error_context.parameters
            })
        app_error.log()
        return default_return


class ErrorCollector:
    """Collects and aggregates errors for batch reporting."""

    def __init__(self):
        self.errors: List[AppError] = []
        self.warnings: List[AppError] = []

    def add(self, error: AppError):
        """Add an error to the collector."""
        if error.severity in (ErrorSeverity.ERROR, ErrorSeverity.CRITICAL):
            self.errors.append(error)
        else:
            self.warnings.append(error)

    def add_exception(
        self,
        exc: Exception,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        context: Optional[str] = None
    ):
        """Add an exception as an AppError."""
        if isinstance(exc, AppError):
            self.add(exc)
        else:
            self.add(AppError(
                message=str(exc),
                category=category,
                severity=severity,
                cause=exc,
                context=context
            ))

    def has_errors(self) -> bool:
        return len(self.errors) > 0

    def has_warnings(self) -> bool:
        return len(self.warnings) > 0

    def clear(self):
        self.errors.clear()
        self.warnings.clear()

    def summary(self) -> Dict[str, Any]:
        return {
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings]
        }

    def log_summary(self, logger: Optional[logging.Logger] = None):
        target_log = logger or log
        if self.errors:
            target_log.error(f"ErrorCollector: {len(self.errors)} errors collected")
            for e in self.errors:
                e.log(target_log)
        if self.warnings:
            target_log.warning(f"ErrorCollector: {len(self.warnings)} warnings collected")
            for w in self.warnings:
                w.log(target_log)

    def raise_if_errors(self, message: str = "Errors collected during operation"):
        """Raise the first error if any errors were collected."""
        if self.errors:
            raise self.errors[0]


# Global error collector for request-scoped error aggregation
_error_collector: Optional[ErrorCollector] = None


def get_error_collector() -> ErrorCollector:
    """Get or create the global error collector."""
    global _error_collector
    if _error_collector is None:
        _error_collector = ErrorCollector()
    return _error_collector


def reset_error_collector():
    """Reset the global error collector."""
    global _error_collector
    _error_collector = None


# Type variable for generic functions
T = TypeVar('T')


def try_operation(
    operation: Callable[[], T],
    error_context: Optional[ErrorContext] = None,
    default: Optional[T] = None,
    collector: Optional[ErrorCollector] = None
) -> Optional[T]:
    """
    Execute an operation with error handling, optionally collecting errors.

    Args:
        operation: Callable to execute
        error_context: Context for error reporting
        default: Default value on error
        collector: Optional error collector to aggregate errors

    Returns:
        Operation result or default on error
    """
    try:
        return operation()
    except AppError as e:
        if collector:
            collector.add(e)
        elif error_context:
            e.details.update({
                "operation": error_context.operation,
                "module": error_context.module
            })
        e.log()
        return default
    except Exception as e:
        app_error = AppError(
            message=str(e),
            category=ErrorCategory.UNKNOWN,
            severity=ErrorSeverity.ERROR,
            cause=e,
            context=error_context.operation if error_context else None
        )
        if collector:
            collector.add(app_error)
        elif error_context:
            app_error.details.update({
                "operation": error_context.operation,
                "module": error_context.module
            })
        app_error.log()
        return default


def format_error_for_user(error: Exception, include_details: bool = False) -> str:
    """
    Format an error message for user display.

    Args:
        error: Exception to format
        include_details: Whether to include technical details

    Returns:
        User-friendly error message
    """
    if isinstance(error, AppError):
        msg = error.message
        if include_details and error.details:
            details_str = ", ".join(f"{k}={v}" for k, v in error.details.items())
            msg += f" ({details_str})"
        return msg
    else:
        return str(error)


# Context manager for error handling scope
class ErrorScope:
    """Context manager for scoped error handling."""

    def __init__(
        self,
        operation: str,
        module: str,
        collector: Optional[ErrorCollector] = None,
        reraise: bool = False
    ):
        self.operation = operation
        self.module = module
        self.collector = collector or get_error_collector()
        self.reraise = reraise
        self.context = ErrorContext(operation=operation, module=module)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val is not None:
            self.collector.add_exception(
                exc_val,
                context=f"Operation: {self.operation}, Module: {self.module}"
            )
            if not self.reraise:
                return True  # Suppress exception
        return False  # Propagate exception

    def run(self, func: Callable[[], T], default: Optional[T] = None) -> Optional[T]:
        """Run a function within this error scope."""
        with self:
            return func()
        return default