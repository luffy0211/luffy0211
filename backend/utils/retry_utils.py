"""
Retry utilities with exponential backoff and progress tracking
"""
import asyncio
import logging
import time
from typing import TypeVar, Callable, Optional, Any
from functools import wraps

logger = logging.getLogger(__name__)

T = TypeVar('T')


async def retry_with_backoff(
    func: Callable[..., T],
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    on_retry: Optional[Callable[[int, Exception], None]] = None,
) -> T:
    """
    Retry an async function with exponential backoff.
    
    Args:
        func: Async function to retry
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential backoff
        on_retry: Optional callback called on each retry with (attempt, exception)
    
    Returns:
        Result of the function call
    
    Raises:
        Last exception if all retries fail
    """
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            if asyncio.iscoroutinefunction(func):
                return await func()
            else:
                return func()
        except Exception as e:
            last_exception = e
            
            if attempt >= max_retries:
                logger.error(f"All {max_retries} retry attempts failed: {e}")
                raise
            
            delay = min(initial_delay * (exponential_base ** attempt), max_delay)
            logger.warning(
                f"Attempt {attempt + 1}/{max_retries + 1} failed: {e}. "
                f"Retrying in {delay:.1f}s..."
            )
            
            if on_retry:
                on_retry(attempt + 1, e)
            
            await asyncio.sleep(delay)
    
    raise last_exception


def retry_async(
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
):
    """
    Decorator for async functions with retry logic.
    
    Usage:
        @retry_async(max_retries=3, initial_delay=2.0)
        async def my_function():
            # Your code here
            pass
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            return await retry_with_backoff(
                lambda: func(*args, **kwargs),
                max_retries=max_retries,
                initial_delay=initial_delay,
                max_delay=max_delay,
                exponential_base=exponential_base,
            )
        return wrapper
    return decorator


class ProgressTracker:
    """Track progress of multi-step operations with retry support."""
    
    def __init__(self, total_steps: int, on_progress: Optional[Callable[[int, int, str], None]] = None):
        self.total_steps = total_steps
        self.current_step = 0
        self.on_progress = on_progress
        self.start_time = time.time()
        self.step_times = []
    
    def update(self, step: int, status: str):
        """Update progress to a specific step."""
        self.current_step = step
        self.step_times.append(time.time())
        
        if self.on_progress:
            self.on_progress(step, self.total_steps, status)
        
        logger.info(f"Progress: {step}/{self.total_steps} - {status}")
    
    def increment(self, status: str):
        """Increment progress by one step."""
        self.update(self.current_step + 1, status)
    
    def get_progress_percent(self) -> int:
        """Get current progress as percentage."""
        return int((self.current_step / self.total_steps) * 100)
    
    def get_elapsed_time(self) -> float:
        """Get elapsed time in seconds."""
        return time.time() - self.start_time
    
    def get_estimated_remaining(self) -> Optional[float]:
        """Estimate remaining time based on average step duration."""
        if self.current_step == 0:
            return None
        
        avg_step_time = self.get_elapsed_time() / self.current_step
        remaining_steps = self.total_steps - self.current_step
        return avg_step_time * remaining_steps


class CheckpointManager:
    """Manage checkpoints for resumable operations."""
    
    def __init__(self):
        self.checkpoints = {}
    
    def save(self, operation_id: str, step: str, data: Any):
        """Save a checkpoint."""
        if operation_id not in self.checkpoints:
            self.checkpoints[operation_id] = {}
        self.checkpoints[operation_id][step] = data
        logger.info(f"Checkpoint saved: {operation_id} - {step}")
    
    def load(self, operation_id: str, step: str) -> Optional[Any]:
        """Load a checkpoint."""
        return self.checkpoints.get(operation_id, {}).get(step)
    
    def has_checkpoint(self, operation_id: str, step: str) -> bool:
        """Check if a checkpoint exists."""
        return step in self.checkpoints.get(operation_id, {})
    
    def clear(self, operation_id: str):
        """Clear all checkpoints for an operation."""
        if operation_id in self.checkpoints:
            del self.checkpoints[operation_id]
            logger.info(f"Checkpoints cleared: {operation_id}")
    
    def get_completed_steps(self, operation_id: str) -> list[str]:
        """Get list of completed steps for an operation."""
        return list(self.checkpoints.get(operation_id, {}).keys())
