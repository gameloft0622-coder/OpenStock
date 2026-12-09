import { beforeEach, describe, expect, it, vi } from 'vitest';

// changePassword goes through auth.api, which Better Auth's own limiter does not cover. With a stolen session
// cookie, unlimited calls would be unlimited guesses at the current password.

const requireUserId = vi.fn();
const changePasswordApi = vi.fn();
vi.mock('@/lib/better-auth/auth', () => ({
    requireUserId: () => requireUserId(),
    auth: { api: { changePassword: (...args: unknown[]) => changePasswordApi(...args) } },
}));
const isRateLimited = vi.fn();
vi.mock('@/lib/rate-limit', () => ({ isRateLimited: (...args: unknown[]) => isRateLimited(...args) }));
vi.mock('next/headers', () => ({ headers: vi.fn().mockResolvedValue(new Headers()) }));
vi.mock('next/cache', () => ({ revalidatePath: vi.fn() }));
vi.mock('next-intl/server', () => ({ getTranslations: vi.fn().mockResolvedValue((key: string) => key) }));

import { changePassword } from '@/lib/actions/profile.actions';

describe('changePassword', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        requireUserId.mockResolvedValue('user-123');
        isRateLimited.mockResolvedValue(false);
        changePasswordApi.mockResolvedValue({});
    });

    it('limits attempts per signed-in user', async () => {
        await changePassword({ currentPassword: 'old-password', newPassword: 'new-password' });
        expect(isRateLimited).toHaveBeenCalledWith('password-change:user:user-123', 5, 15 * 60);
        expect(changePasswordApi).toHaveBeenCalledTimes(1);
    });

    it('stops before checking the password once the limit is hit', async () => {
        isRateLimited.mockResolvedValue(true);
        await expect(changePassword({ currentPassword: 'guess', newPassword: 'new-password' }))
            .resolves.toEqual({ success: false, error: 'tooManyAttempts' });
        expect(changePasswordApi).not.toHaveBeenCalled();
    });

    it('rejects signed-out calls before counting or calling Better Auth', async () => {
        requireUserId.mockRejectedValue(new Error('Unauthorized'));
        await expect(changePassword({ currentPassword: 'x', newPassword: 'y' })).rejects.toThrow('Unauthorized');
        expect(isRateLimited).not.toHaveBeenCalled();
        expect(changePasswordApi).not.toHaveBeenCalled();
    });
});
