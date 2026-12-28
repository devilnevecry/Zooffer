import { NextResponse, type NextRequest } from "next/server";

/** Capture the internal requested path for auth redirects; never trust a client-supplied header. */
export function proxy(request: NextRequest) {
  const headers = new Headers(request.headers);
  headers.set("x-zooffer-request-path", request.nextUrl.pathname + request.nextUrl.search);
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: ["/account/:path*", "/admin/:path*"] };
