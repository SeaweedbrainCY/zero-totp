from database.session_repo import SessionRepo
from database.session_token_repo import  SessionTokenRepo
from database.refresh_token_repo import RefreshTokenRepo

def revokeAllSessionsButTheCurrentOne(userid:int, sessionToken:str):
    sessionRepo = SessionRepo()
    sessionTokenRepo = SessionTokenRepo()
    refreshTokenRepo = RefreshTokenRepo()


    current_session_token = sessionTokenRepo.get_session_token(token=sessionToken)
    # Revoke all other sessions
    sessionRepo.revoke_all_user_session_but_current(user_id=userid, current_session_id=current_session_token.session.id)

    # Revoke all other session token and refresh token of the current session
    sessionTokenRepo.revoke_all_user_session_token_but_current(user_id=userid, current_session_token=current_session_token.token)
    refreshTokenRepo.revoke_all_user_session_token_but_current(userid, current_session_token.id)
